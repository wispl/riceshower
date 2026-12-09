import csv
import glob
import re
import sqlite3
from collections import defaultdict
from statistics import mean

from db import get_connection

def import_jbis_csvs(
    conn: sqlite3.Connection,
    csv_pattern: str = "data/siresByYear*.csv",
) -> None:
    def normalize_name(name: str) -> str:
        cleaned = re.sub(r"\([A-Z]{2,3}\)", "", name)
        return re.sub(r"\s+", " ", cleaned).strip().lower()

    aei: dict[str, list[float]] = defaultdict(list)

    for path in sorted(glob.glob(csv_pattern)):
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                raw_name = row.get("Name of Stallion", "").strip()
                raw_aei = row.get("AEI", "").strip()
                if not raw_name or not raw_aei:
                    continue
                try:
                    aei[normalize_name(raw_name)].append(float(raw_aei))
                except ValueError:
                    continue

    if not aei:
        print("No stallion AEI records found.")
        return

    avg_aei = {name: round(mean(vals), 4) for name, vals in aei.items()}

    rows = conn.execute(
        "SELECT horse_id, horse_name, sire_name FROM horses"
    ).fetchall()

    updates: list[tuple[float | None, float | None, str]] = []
    for horse_id, horse_name, sire_name in rows:
        h_aei = avg_aei.get(normalize_name(horse_name)) if horse_name else None
        p_aei = avg_aei.get(normalize_name(sire_name)) if sire_name else None
        if h_aei is not None or p_aei is not None:
            updates.append((h_aei, p_aei, horse_id))

    conn.executemany(
        """
        UPDATE horses
        SET aei = COALESCE(?, aei),
            parent_aei = COALESCE(?, parent_aei)
        WHERE horse_id = ?
        """,
        updates,
    )
    conn.commit()
    print(f"Loaded {len(avg_aei):,} unique stallions | Updated {len(updates):,} horse rows.")
    
if __name__ == "__main__":
    conn = get_connection()
try:
    import_jbis_csvs(conn)
finally:
    conn.close()
