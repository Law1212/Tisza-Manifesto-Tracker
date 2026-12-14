import datetime as dt, json, math, re, sqlite3, sys, time, urllib.robotparser
import ollama, requests, trafilatura

SECTIONS = ["belfold", "gazdasag"]
START = dt.date(2026, 5, 12)         # the government took office
MAX_PAGES = 1000                     # START decides where to stop
PAUSE = 0.5                          # seconds to wait after each request
BATCH = 3                            # articles to fetch before evaluating
MAX_BATCHES = 10000                  # effectively no limit
MIN_SCORE = 0.6                      # check promises at least this similar
MAX_TOP = 5                          # but never more than this per article
MODEL, EMBED = "gemma4:12b", "bge-m3"
AGENT = "manifesto-tracker"
HEADERS = {"User-Agent": AGENT, "Connection": "close"}

def get(url):
    """Make one request; after a timeout or lost connection, wait and retry."""
    for wait in (60, 300, 900, None):
        try:
            reply = requests.get(url, headers=HEADERS, timeout=60)
            break
        except (requests.exceptions.Timeout,
                requests.exceptions.ConnectionError) as error:
            if wait is None:
                raise
            print(f"  no answer, retrying in {wait} s:", error)
            time.sleep(wait)
    time.sleep(PAUSE)
    if reply.status_code in (403, 429, 503):
        sys.exit(f"Server said {reply.status_code}. Stopping; try much later.")
    reply.raise_for_status()
    return reply.text

robots = urllib.robotparser.RobotFileParser()
robots.parse(get("https://telex.hu/robots.txt").splitlines())

db = sqlite3.connect("manifesto_clean.db")
db.execute("ATTACH 'news.db' AS news")
db.execute("""CREATE TABLE IF NOT EXISTS news.articles
    (url TEXT PRIMARY KEY, date TEXT, title TEXT, text TEXT)""")
db.execute("""CREATE TABLE IF NOT EXISTS evidence_log
    (promise_id INTEGER, url TEXT, date TEXT, status TEXT, quote TEXT,
     PRIMARY KEY (promise_id, url))""")
db.execute("CREATE TABLE IF NOT EXISTS checked (url TEXT PRIMARY KEY)")
columns = [c[1] for c in db.execute("PRAGMA main.table_info(promises)")]
for column in ("status", "source_url", "source_date"):
    if column not in columns:
        db.execute(f"ALTER TABLE promises ADD COLUMN {column} TEXT")
db.execute("UPDATE promises SET status = '3 nothing found' WHERE status IS NULL")
db.commit()

def embed(text):
    v = ollama.embed(model=EMBED, input=text)["embeddings"][0]
    length = math.sqrt(sum(x * x for x in v))
    return [x / length for x in v]

promises = [(i, q, embed(q)) for i, q in
            db.execute("SELECT id, quote_hu FROM promises").fetchall()]

# The model fills these in order, so it compares before it decides
fields = {
    "promise_requires": {"type": "string"},
    "article_reports": {"type": "string"},
    "same_subject": {"type": "boolean"},
    "quote": {"type": "string"},
    "status": {"type": "string",
               "enum": ["unrelated", "in_progress", "done"]}}
schema = {"type": "object", "properties": fields, "required": list(fields)}

PROMPT = """You are a strict fact-checker. Decide whether a Hungarian news
article proves government action on one specific promise. Most articles
do NOT. When in doubt, answer unrelated.

1. promise_requires: what exactly must the government do?
2. article_reports: what concrete action does the article report?
3. same_subject: is that action the very thing promised? Shared words or
   a shared topic are not enough. Example: holding an air show at a
   military airfield is NOT an airport development programme.
4. quote: the sentence that proves the action, copied exactly.
5. status:
- unrelated: same_subject is false, or there is no government action
- in_progress: a concrete step toward exactly this promise
- done: the whole promise is in force or delivered, not just announced

Promise: {promise}
Text around the promise in the manifesto: {context}

Article dated {date}: {title}
{text}
"""

contexts = dict(db.execute("SELECT id, context FROM promises").fetchall())

def squash(s):
    return " ".join(s.split())

def update_promise(pid):
    """Store the best article: "done" first, then the highest score."""
    best = db.execute("""SELECT status, url, date FROM evidence_log
        WHERE promise_id = ? AND status IN ('done', 'in_progress')
        ORDER BY status = 'done' DESC, score DESC, date DESC LIMIT 1""",
        (pid,)).fetchone()
    if best:
        label = "1 done" if best[0] == "done" else "2 in progress"
        db.execute("""UPDATE promises SET status = ?, source_url = ?,
            source_date = ? WHERE id = ?""", (label, best[1], best[2], pid))
        print(f"    promise {pid}: {label}, best source {best[1]}")

# Score the evidence you collected before this change, without Gemma
if "score" not in [c[1] for c in
                   db.execute("PRAGMA main.table_info(evidence_log)")]:
    db.execute("ALTER TABLE evidence_log ADD COLUMN score REAL")
vectors = {pid: v for pid, _, v in promises}
for pid, url, title, text in db.execute("""SELECT e.promise_id, e.url,
        a.title, a.text FROM evidence_log e
        JOIN news.articles a ON a.url = e.url
        WHERE e.score IS NULL""").fetchall():
    if pid in vectors:
        article = embed(title + "\n" + text[:2000])
        score = sum(a * b for a, b in zip(article, vectors[pid]))
        db.execute("""UPDATE evidence_log SET score = ?
            WHERE promise_id = ? AND url = ?""", (score, pid, url))
for pid in vectors:
    update_promise(pid)
db.commit()

def evaluate(url, date, title, text):
    target = embed(title + "\n" + text[:2000])
    scored = sorted(((sum(a * b for a, b in zip(target, vector)), pid, quote_hu)
                     for pid, quote_hu, vector in promises), reverse=True)
    print("    top scores:", [(p, round(x, 2)) for x, p, _ in scored[:MAX_TOP]])
    closest = [x for x in scored[:MAX_TOP] if x[0] >= MIN_SCORE]
    for score, pid, promise in closest:
        message = PROMPT.format(promise=promise, context=contexts[pid],
                                date=date, title=title, text=text[:8000])
        result = None
        for attempt in (0.0, 0.3):      # second try with a bit of variation
            reply = ollama.chat(
                model=MODEL, think=False, format=schema,
                messages=[{"role": "user", "content": message}],
                options={"temperature": attempt, "num_ctx": 16384,
                         "num_predict": 1500, "repeat_penalty": 1.1})
            try:
                result = json.loads(reply.message.content)
                break
            except json.JSONDecodeError:
                print(f"    bad answer for promise {pid}")
        if result is None:
            with open("failed.txt", "a") as f:
                f.write(f"{pid} {url}\n")
            continue
        status, quote = result["status"], result["quote"]
        if status == "unrelated" or not result["same_subject"]:
            continue
        if not quote.strip() or squash(quote) not in squash(text):
            status = "unverified"
        db.execute("""INSERT OR REPLACE INTO evidence_log
            (promise_id, url, date, status, quote, score)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (pid, url, date, status, quote, score))
        update_promise(pid)

batch, batches = [], 0

def evaluate_batch():
    global batches
    batches += 1
    print(f"Evaluating batch {batches}/{MAX_BATCHES}")
    for url, date, title, text in batch:
        print(" ", url)
        evaluate(url, date, title, text)
        db.execute("INSERT OR IGNORE INTO checked VALUES (?)", (url,))
        db.commit()
    batch.clear()
    if batches >= MAX_BATCHES:
        print("Done. Status counts:")
        for row in db.execute(
                "SELECT status, COUNT(*) FROM promises GROUP BY status"):
            print(" ", row)
        sys.exit()

pattern = r"/(?:%s)/(\d{4})/(\d\d)/(\d\d)/[a-z0-9-]+" % "|".join(SECTIONS)
checked = {r[0] for r in db.execute("SELECT url FROM checked")}
seen = set()

for section in SECTIONS:
    stale = 0   # list pages in a row with nothing new on them
    for number in range(1, MAX_PAGES + 1):
        html = get(f"https://telex.hu/rovat/{section}?oldal={number}")
        fresh = {}
        for m in re.finditer(pattern, html):
            url = "https://telex.hu" + m.group(0)
            if url not in seen:
                fresh[url] = dt.date(*map(int, m.groups()))
        seen.update(fresh)
        stale = 0 if fresh else stale + 1
        older = sum(date < START for date in fresh.values())
        links = {url: date.isoformat()
                 for url, date in fresh.items() if date >= START}
        print(f"{section} page {number}: {len(links)} links")

        for url, date in links.items():
            if url in checked or not robots.can_fetch(AGENT, url):
                continue
            row = db.execute("""SELECT date, title, text FROM news.articles
                WHERE url = ?""", (url,)).fetchone()
            if not row:
                try:
                    html = get(url)
                except requests.RequestException as error:
                    print("  skipped", url, error)
                    continue
                text = trafilatura.extract(html)
                if not text:
                    continue
                title = trafilatura.extract_metadata(html).title or ""
                row = (date, title, text)
                db.execute("INSERT INTO news.articles VALUES (?, ?, ?, ?)",
                           (url, *row))
                db.commit()
            batch.append((url, *row))
            if len(batch) == BATCH:
                evaluate_batch()

        # Stop when most of the new links are older than the start date
        if older > len(fresh) / 2:
            print(f"{section}: reached {START}")
            break
        if stale == 3:
            print(f"WARNING: {section}: no new links on 3 pages, "
                  f"stopped at page {number}")
            break
    else:
        print(f"WARNING: {section}: hit MAX_PAGES before {START}")

if batch:
    evaluate_batch()

print("Finished. Status counts:")
for row in db.execute(
        "SELECT status, COUNT(*) FROM promises GROUP BY status"):
    print(" ", row)