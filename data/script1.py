import json, re, sqlite3, pdfplumber, ollama
from collections import Counter

PDF = "manifesto.pdf"
FIRST_PAGE = 1   # first PDF page AFTER the table of contents
LIMIT = None        # number of sections to process; None = all
MODEL = "gemma4:12b"
SECTIONS = [f"{c}.{s}" for c, n in [(1, 6), (2, 9), (3, 10), (4, 5)]
            for s in range(1, n + 1)]

def read_blocks():
    """Return (page number, is_heading, text) for every paragraph."""
    blocks = []
    with pdfplumber.open(PDF) as pdf:
        # Some fonts in this PDF store "ő" as "!". Find those fonts.
        broken = set()
        for page in pdf.pages:
            c = page.chars
            for a, b, d in zip(c, c[1:], c[2:]):
                if b["text"] == "!" and a["text"].islower() and d["text"].islower():
                    broken.add(b["fontname"])

        # The page number is in the footer, on the left or the right
        numbers = {}
        for index, page in enumerate(pdf.pages, start=1):
            for w in page.extract_words():
                if w["top"] > page.height - 50 and re.fullmatch(r"\d{1,3}", w["text"]):
                    numbers[index] = int(w["text"])
        offsets = Counter(i - n for i, n in numbers.items())
        offset = offsets.most_common(1)[0][0] if offsets else 0

        for index, page in enumerate(pdf.pages, start=1):
            if index < FIRST_PAGE:
                continue
            for ch in page.chars:
                if ch["text"] == "!" and ch["fontname"] in broken:
                    ch["text"] = "ő"
            # Body text and headings are Regular or Bold. Charts use
            # Light and Medium, and the footer sits at the very bottom.
            body = page.filter(lambda o: o["object_type"] != "char" or (
                o["fontname"].endswith(("-Regular", "-Bold"))
                and o["bottom"] < page.height - 40))
            number = numbers.get(index, index - offset)
            previous = None
            for line in body.extract_text_lines():
                text = line["text"].strip()
                size = line["chars"][len(line["chars"]) // 2]["size"]
                new = (previous is None or text.startswith("»")
                       or abs(size - previous[1]) > 0.5
                       or line["top"] - previous[0] > size * 1.45)
                if new:
                    blocks.append([number, size >= 13, text])
                elif blocks[-1][2].endswith("-") and text[0].islower():
                    blocks[-1][2] = blocks[-1][2][:-1] + text
                else:
                    blocks[-1][2] += " " + text
                previous = (line["top"], size)
    return blocks

blocks = read_blocks()

starts, pos = [], 0
for sec in SECTIONS:
    for i in range(pos, len(blocks)):
        if blocks[i][1] and re.match(rf"{re.escape(sec)}(?!\d)", blocks[i][2]):
            starts.append((sec, i))
            pos = i + 1
            break
    else:
        print("WARNING: heading not found:", sec)

def sentences(part):
    result = []
    for page, heading, text in part:
        if heading:
            result.append((page, "## " + text))
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÖŐÚÜŰ„])",
                                 text.lstrip("» ")):
            result.append((page, sentence))
    return result

schema = {"type": "object", "required": ["results"], "properties": {
    "results": {"type": "array", "items": {
        "type": "object", "required": ["sentence", "type", "quote_en"],
        "properties": {
            "sentence": {"type": "integer"},
            "type": {"type": "string",
                     "enum": ["problem", "slogan_or_value", "promise"]},
            "quote_en": {"type": "string"}}}}}}

PROMPT = """Below are numbered sentences from the manifesto of a Hungarian
party that wants to govern. Classify EVERY sentence:
- problem: describes the past or present situation, or criticises
- slogan_or_value: praise, ideals or vague ambition that cannot be checked
- promise: says what the party will DO or achieve, and can later be checked

Hungarian often uses the present tense for promises. "Megfelezzük a
terheket" (we will halve the burden) is a promise. "A gazdaság
stagnál" (the economy is stagnating) is a problem.

For a promise, give a faithful English translation in quote_en.
Otherwise leave quote_en empty.

"""

db = sqlite3.connect("manifesto.db")
db.execute("DROP TABLE IF EXISTS promises")
db.execute("""CREATE TABLE promises (id INTEGER PRIMARY KEY, section TEXT,
    page INTEGER, quote_hu TEXT, quote_en TEXT, context TEXT)""")

ends = [i for _, i in starts[1:]] + [len(blocks)]
for (sec, start), end in list(zip(starts, ends))[:LIMIT]:
    sents = sentences(blocks[start:end])
    # Leave out everything under a "Problémák" (problems) heading
    candidates, problems = [], False
    for i, (_, text) in enumerate(sents):
        if text.startswith("## "):
            problems = "problém" in text.lower()
        elif not problems:
            candidates.append(i)
    for first in range(0, len(candidates), 20):
        batch = candidates[first:first + 20]
        reply = ollama.chat(
            model=MODEL,
            think=False,
            messages=[{"role": "user", "content": PROMPT +
                       "\n".join(f"[{i}] {sents[i][1]}" for i in batch)}],
            format=schema,
            options={"temperature": 0, "num_ctx": 8192})
        found = {r["sentence"]: r["quote_en"]
                 for r in json.loads(reply.message.content)["results"]
                 if r["type"] == "promise"}
        for i, english in sorted(found.items()):
            if i not in batch:
                continue
            page, quote = sents[i]
            context = " ".join(s for _, s in sents[max(i - 2, 0):i + 3])
            db.execute("""INSERT INTO promises
                (section, page, quote_hu, quote_en, context)
                VALUES (?, ?, ?, ?, ?)""", (sec, page, quote, english, context))
        db.commit()
    print("Finished section", sec)
db.close()