import json, math, sqlite3, ollama

MODEL = "gemma4:12b"
EMBED = "bge-m3"     # finds articles on the same topic
TOP = 8              # articles to read per promise

db = sqlite3.connect("manifesto_clean.db")
db.execute("ATTACH 'news.db' AS news")
db.execute("""CREATE TABLE IF NOT EXISTS vectors
    (url TEXT PRIMARY KEY, vector TEXT)""")
db.execute("""CREATE TABLE IF NOT EXISTS evidence_log
    (promise_id INTEGER, url TEXT, date TEXT, status TEXT, quote TEXT,
     PRIMARY KEY (promise_id, url))""")

def embed(text):
    v = ollama.embed(model=EMBED, input=text)["embeddings"][0]
    length = math.sqrt(sum(x * x for x in v))
    return [x / length for x in v]

have = {r[0] for r in db.execute("SELECT url FROM vectors")}
for url, title, text in db.execute(
        "SELECT url, title, text FROM news.articles").fetchall():
    if url not in have:
        db.execute("INSERT INTO vectors VALUES (?, ?)",
                   (url, json.dumps(embed(title + "\n" + text[:2000]))))
        db.commit()
vectors = {u: json.loads(v) for u, v in db.execute("SELECT * FROM vectors")}

schema = {"type": "object", "required": ["quote", "status"], "properties": {
    "quote": {"type": "string"},
    "status": {"type": "string",
               "enum": ["unrelated", "in_progress", "done"]}}}

PROMPT = """Does this Hungarian news article show action by the government
on this promise?
- unrelated: a different topic, or no concrete government action
- in_progress: a concrete step (bill submitted, decision, budget, start)
- done: the whole promise is now in force or delivered. An announcement
  or a plan is NOT done.
quote: the sentence of the article that proves it, copied exactly.

Promise: {promise}

Article dated {date}: {title}
{text}
"""

def squash(s):
    return " ".join(s.split())

promises = db.execute("SELECT id, quote_hu FROM promises").fetchall()
for n, (pid, promise) in enumerate(promises, start=1):
    target = embed(promise)
    best = sorted(vectors, key=lambda u: -sum(
        a * b for a, b in zip(target, vectors[u])))[:TOP]
    for url in best:
        if db.execute("SELECT 1 FROM evidence_log WHERE promise_id=? AND url=?",
                      (pid, url)).fetchone():
            continue
        date, title, text = db.execute(
            "SELECT date, title, text FROM news.articles WHERE url=?",
            (url,)).fetchone()
        reply = ollama.chat(
            model=MODEL, think=False, format=schema,
            messages=[{"role": "user", "content": PROMPT.format(
                promise=promise, date=date, title=title, text=text[:8000])}],
            options={"temperature": 0, "num_ctx": 8192})
        result = json.loads(reply.message.content)
        status, quote = result["status"], result["quote"]
        # Don't trust a verdict whose proof isn't really in the article
        if status != "unrelated" and (
                not quote.strip() or squash(quote) not in squash(text)):
            status = "unverified"
        db.execute("INSERT INTO evidence_log VALUES (?, ?, ?, ?, ?)",
                   (pid, url, date, status, quote))
        db.commit()
    print(f"Checked promise {n}/{len(promises)}")

db.execute("DROP TABLE IF EXISTS status")
db.execute("""CREATE TABLE status AS
    SELECT p.id, p.page, p.quote_en,
      CASE WHEN SUM(e.status = 'done') > 0 THEN '1 done'
           WHEN SUM(e.status = 'in_progress') > 0 THEN '2 in progress'
           ELSE '3 nothing found' END AS status,
      GROUP_CONCAT(CASE WHEN e.status IN ('done', 'in_progress')
                        THEN e.url END, ' ') AS sources
    FROM promises p LEFT JOIN evidence_log e ON e.promise_id = p.id
    GROUP BY p.id""")
db.commit()
# Copy the status and the article link into the promises table itself
columns = [c[1] for c in db.execute("PRAGMA main.table_info(promises)")]
for column in ("status", "source_url", "source_date"):
    if column not in columns:
        db.execute(f"ALTER TABLE promises ADD COLUMN {column} TEXT")

for (pid,) in db.execute("SELECT id FROM promises").fetchall():
    # "done" beats "in progress"; within the same status, take the newest
    best = db.execute("""SELECT status, url, date FROM evidence_log
        WHERE promise_id = ? AND status IN ('done', 'in_progress')
        ORDER BY status = 'done' DESC, date DESC LIMIT 1""", (pid,)).fetchone()
    if best:
        status = "1 done" if best[0] == "done" else "2 in progress"
        url, date = best[1], best[2]
    else:
        status, url, date = "3 nothing found", None, None
    db.execute("""UPDATE promises SET status = ?, source_url = ?,
        source_date = ? WHERE id = ?""", (status, url, date, pid))
db.commit()

for row in db.execute("SELECT status, COUNT(*) FROM status GROUP BY status"):
    print(row)