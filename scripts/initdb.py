import csv
import os
import sqlite3

# First iteration of the webscraper used a csv file, which was a mistake.
# This is a script to export the csv as a sqlite file. Run it only once!

NUMERIC_TYPES = {
    "win_rate": "REAL",
    "G1": "INTEGER",
    "G2": "INTEGER",
    "G3": "INTEGER",
}


def create_database(
    csv_path: str = "horses.csv",
    db_path: str = "horses.db",
) -> None:
    if os.path.exists(db_path):
        print(f"{db_path} already exists. Skipping initialization.")
        return

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    def col_def(col: str) -> str:
        if col == "horse_id":
            return f'"{col}" TEXT PRIMARY KEY'
        return f'"{col}" {NUMERIC_TYPES.get(col, "TEXT")}'

    def coerce_val(col: str, val: str | None):
        if val is None or val == "":
            return None
        if col == "win_rate":
            return float(val)
        if col in {"G1", "G2", "G3"}:
            return int(float(val))
        return val

    conn = sqlite3.connect(db_path, timeout=30.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")

        cols_sql = ", ".join(col_def(col) for col in fieldnames)
        conn.execute(
            f"""
            CREATE TABLE horses (
                {cols_sql},
                jbisid TEXT,
                aei REAL,
                parent_aei REAL
            )
            """
        )

        placeholders = ", ".join("?" for _ in fieldnames)
        col_names = ", ".join(f'"{c}"' for c in fieldnames)
        conn.executemany(
            f"INSERT OR IGNORE INTO horses ({col_names}) VALUES ({placeholders})",
            [[coerce_val(c, r.get(c)) for c in fieldnames] for r in rows],
        )
        conn.execute("CREATE INDEX idx_jbisid ON horses(jbisid);")
        conn.commit()
        print(f"Created {db_path} and imported {len(rows):,} rows.")
    finally:
        conn.close()


if __name__ == "__main__":
    create_database()
