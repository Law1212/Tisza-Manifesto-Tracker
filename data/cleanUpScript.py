import json, sqlite3, ollama

SOURCE = "manifesto.db"        # only read, never changed
TARGET = "manifesto_clean.db"  # the results go here
MODEL = "gemma4:12b"

def ask(prompt, fields):
    schema = {"type": "object", "properties": fields, "required": list(fields)}
    reply = ollama.chat(model=MODEL, think=False,
                        messages=[{"role": "user", "content": prompt}],
                        format=schema,
                        options={"temperature": 0, "num_ctx": 8192})
    return json.loads(reply.message.content)

TRANSLATE = """Check this translation of a Hungarian manifesto sentence.
If the meaning is correct and complete, return it unchanged. If not,
correct it. Write promises with "We will". Use the context only to
understand the sentence; translate only the sentence.

Hungarian: {hu}
English: {en}
Context: {context}
"""

JUDGE = """A tracker will use news articles to decide whether a government
kept a promise. Decide if this promise can be tracked that way.

Keep it (trackable=true) only if it names at least one specific thing a
news article could report as done or not done: a number or deadline, a
law or rule changed, a named programme launched, an institution created,
a ban or a payment introduced.

Reject it (trackable=false) if it is only a direction, value or aim with
no specific action, such as "improve the business environment", "put
SMEs at the centre" or "strengthen legal certainty".
If one part of the sentence is specific, keep it.

evidence: the event a news article would have to report to show the
promise was kept. Leave it empty if there is none.

Promise: {en}
"""

source = sqlite3.connect(SOURCE)
source.row_factory = sqlite3.Row
rows = source.execute("SELECT * FROM promises ORDER BY id").fetchall()

db = sqlite3.connect(TARGET)
for table in ("promises", "rejected"):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {table} (id INTEGER PRIMARY KEY,
        section TEXT, page INTEGER, quote_hu TEXT, quote_en TEXT, context TEXT,
        quote_en_original TEXT, evidence TEXT)""")
done = {r[0] for r in db.execute(
    "SELECT id FROM promises UNION SELECT id FROM rejected")}

for n, row in enumerate(rows, start=1):
    if row["id"] in done:
        continue
    english = ask(TRANSLATE.format(hu=row["quote_hu"], en=row["quote_en"],
                                   context=row["context"]),
                  {"quote_en": {"type": "string"}})["quote_en"].strip()
    english = english or row["quote_en"]
    verdict = ask(JUDGE.format(en=english),
                  {"evidence": {"type": "string"},
                   "trackable": {"type": "boolean"}})
    table = "promises" if verdict["trackable"] else "rejected"
    db.execute(f"INSERT INTO {table} VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (row["id"], row["section"], row["page"], row["quote_hu"],
                english, row["context"], row["quote_en"], verdict["evidence"]))
    db.commit()
    print(f"{n}/{len(rows)} id {row['id']}: {table}")

for table in ("promises", "rejected"):
    print(table, db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])