
import sqlite3
import csv
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "dataset"

for db in sorted(DATA.glob("*.sqlite")):
    print(f"\n{'=' * 70}")
    print(f"DATABASE: {db.name}")
    print("=" * 70)

    conn = sqlite3.connect(
        f"{db.as_uri()}?mode=ro", uri=True
    )
    conn.row_factory = sqlite3.Row

    tables = conn.execute("""
        SELECT name, sql
        FROM sqlite_master
        WHERE type = 'table'
    """).fetchall()

    for table in tables:
        name = table["name"]
        safe = '"' + name.replace('"', '""') + '"'

        print(f"\nTABLE: {name}")
        print(table["sql"])

        count = conn.execute(
            f"SELECT COUNT(*) FROM {safe}"
        ).fetchone()[0]

        print(f"Total rows: {count}")

        print("\nSample records:")

        for row in conn.execute(
            f"SELECT * FROM {safe} LIMIT 3"
        ):
            print(dict(row))

    conn.close()

print("\nREQUEST ANALYSIS")

with open(
    DATA / "marketing_requests.csv",
    encoding="utf-8-sig"
) as f:
    requests = list(csv.DictReader(f))

print("Total requests:", len(requests))
print("Objectives:", Counter(r["objective"] for r in requests))
print("Campaigns:", Counter(r["campaign_id"] for r in requests))
print("Secondary metrics:",
      Counter(r["secondary_metric"] for r in requests))

media = [
    p for p in (DATA / "media").rglob("*")
    if p.is_file()
]

print("\nMEDIA ANALYSIS")
print("Total media files:", len(media))
print("Media formats:", Counter(p.suffix.lower() for p in media))

print("\nTotal media size (MB):",
      round(sum(p.stat().st_size for p in media) / 1024**2, 2))
