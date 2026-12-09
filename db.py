import sqlite3

# We use a database to take advantage of using asyncio for webscraping.
# With a file, our speeds will be limited by two things, network latency
# and file locking and relocking. Since the threads will contest a file,
# moving to a database allows us to take more advantage of async by removing
# the need for the locks. The scraping code has also be optimized which leaves
# just network latency, which is already handled by running multiple jobs.


def get_connection(db_path: str = "data/horses.db") -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=10000;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS horses (
            horse_id TEXT PRIMARY KEY,
            horse_name TEXT,
            generation TEXT,
            barn TEXT,
            sire_id TEXT,
            sire_name TEXT,
            win_rate REAL,
            G1 INTEGER,
            G2 INTEGER,
            G3 INTEGER,
            jbisid TEXT,
            aei REAL,
            parent_aei REAL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_jbisid ON horses(jbisid);")
    conn.commit()
    return conn


def fetch_scraped_ids(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT horse_id FROM horses").fetchall()
    return {row[0] for row in rows}


def fetch_remaining_jbis(conn: sqlite3.Connection) -> tuple[int, list[tuple[str, str]]]:
    total = conn.execute("SELECT COUNT(*) FROM horses").fetchone()[0]
    remaining = conn.execute(
        "SELECT horse_id, horse_name, sire_name FROM horses WHERE jbisid IS NULL"
    ).fetchall()
    return total, remaining


def insert_batch(conn: sqlite3.Connection, records: list[dict]) -> None:
    if not records:
        return
    conn.executemany(
        """
        INSERT OR IGNORE INTO horses (
            horse_id, horse_name, generation, barn,
            sire_id, sire_name, win_rate, G1, G2, G3
        ) VALUES (
            :horse_id, :horse_name, :generation, :barn,
            :sire_id, :sire_name, :win_rate, :G1, :G2, :G3
        )
        """,
        records,
    )
    conn.commit()


def update_batch(
    conn: sqlite3.Connection,
    updates: list[tuple[str, float | None, str]],
) -> None:
    if not updates:
        return
    conn.executemany(
        "UPDATE horses SET jbisid = ?, aei = ?, parent_aei = ? WHERE horse_id = ?",
        updates,
    )
    conn.commit()
