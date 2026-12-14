import re, sqlite3, sys, time, datetime as dt, urllib.robotparser
import requests, trafilatura

SECTIONS = ["belfold", "gazdasag"]   # domestic and economy
START = dt.date(2026, 5, 12)         # the government took office
MAX_PAGES = 1000                     # safety limit per section
PAUSE = 2                            # seconds between requests
AGENT = "manifesto-tracker (personal research project)"

robots = urllib.robotparser.RobotFileParser("https://telex.hu/robots.txt")
robots.read()
session = requests.Session()
session.headers["User-Agent"] = AGENT

def get(url):
    if not robots.can_fetch(AGENT, url):
        sys.exit(f"Telex's robots.txt does not allow fetching {url}")
    time.sleep(PAUSE)
    reply = session.get(url, timeout=30)
    reply.raise_for_status()
    return reply.text

db = sqlite3.connect("news.db")
db.execute("""CREATE TABLE IF NOT EXISTS articles
    (url TEXT PRIMARY KEY, date TEXT, title TEXT, text TEXT)""")

# 1. Collect links, newest first, until we pass the start date
links = {}
for section in SECTIONS:
    for number in range(1, MAX_PAGES + 1):
        html = get(f"https://telex.hu/rovat/{section}?oldal={number}")
        pattern = r"/(?:%s)/(\d{4})/(\d\d)/(\d\d)/[a-z0-9-]+" % "|".join(SECTIONS)
        new = 0
        for m in re.finditer(pattern, html):
            date = dt.date(*map(int, m.groups()))
            url = "https://telex.hu" + m.group(0)
            if date >= START and url not in links:
                links[url] = date
                new += 1
        print(f"{section} page {number}: {new} new links")
        if not new:
            break

# 2. Download the articles we don't have yet
saved = {r[0] for r in db.execute("SELECT url FROM articles")}
todo = [u for u in links if u not in saved]
for n, url in enumerate(todo, start=1):
    try:
        html = get(url)
        text = trafilatura.extract(html)
        meta = trafilatura.extract_metadata(html)
        if text:
            db.execute("INSERT INTO articles VALUES (?, ?, ?, ?)",
                       (url, links[url].isoformat(), meta.title or "", text))
            db.commit()
        print(f"{n}/{len(todo)} {url}")
    except requests.RequestException as error:
        print("Skipped", url, error)