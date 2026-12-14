import json
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "data" / "manifesto_clean.db"
OUTPUT = ROOT / "public" / "promises.json"

STATUS_MAP = {
    "1 done": "done",
    "2 in progress": "in_progress",
    "3 nothing found": "not_found",
}


def main():
    if not DATABASE.exists():
        raise FileNotFoundError(f"Promise database not found: {DATABASE}")

    with sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True) as db:
        rows = db.execute(
            """
            SELECT p.id, p.section, p.page, p.quote_hu, p.quote_en, p.status,
                   p.source_url, p.source_date, e.quote
            FROM promises AS p
            LEFT JOIN evidence_log AS e
              ON e.promise_id = p.id AND e.url = p.source_url
            ORDER BY p.id
            """
        ).fetchall()

    promises = []
    for (
        promise_id,
        section,
        page,
        quote_hu,
        quote_en,
        status,
        source_url,
        source_date,
        evidence,
    ) in rows:
        if status not in STATUS_MAP:
            raise ValueError(f"Unknown status {status!r} for promise {promise_id}")
        promises.append(
            {
                "id": promise_id,
                "section": section,
                "page": page,
                "quoteHu": quote_hu,
                "quoteEn": quote_en,
                "status": STATUS_MAP[status],
                "sourceUrl": source_url,
                "sourceDate": source_date,
                "evidence": evidence,
            }
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generatedAt": datetime.now().astimezone().isoformat(timespec="minutes"),
        "promises": promises,
    }
    OUTPUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Exported {len(promises)} promises to {OUTPUT}")


if __name__ == "__main__":
    main()
