import asyncio
import os
import re
import sys
from statistics import mean

from bs4 import BeautifulSoup, SoupStrainer

from db import fetch_remaining_jbis, get_connection, update_batch
from session import CONCURRENCY, close_session, fetch

sys.stdout.reconfigure(line_buffering=True)


async def parse(
    semaphore: asyncio.Semaphore,
    horse_id: str,
    horse_name: str,
    sire_name: str,
    sire_cache: dict[str, float | None],
) -> tuple[str, str, float | None, float | None, str | None]:
    JBIS_SEARCH_STRAINER = SoupStrainer("a", href=re.compile(r"^/horse/\d+/$"))
    JBIS_BMS_STRAINER = SoupStrainer("div", class_="data-7__inner")

    async with semaphore:
        if not horse_name:
            return horse_id, "", None, None, None

        def normalize_name(name: str) -> str:
            cleaned = re.sub(r"\([A-Z]{2,3}\)", "", name)
            return re.sub(r"\s+", " ", cleaned).strip().lower()

        def parse_jbisid(search_html: str, target_raw: str) -> str | None:
            soup = BeautifulSoup(search_html, "lxml", parse_only=JBIS_SEARCH_STRAINER)
            target_name = normalize_name(target_raw)
            for link in soup.find_all(
                "a", class_="txt-link", href=re.compile(r"^/horse/\d+/$")
            ):
                if normalize_name(link.get_text(strip=True)) == target_name:
                    m = re.search(r"/horse/(\d+)/", link["href"])
                    if m:
                        return m.group(1)
            return None

        def parse_aei(bms_html: str) -> float | None:
            soup = BeautifulSoup(bms_html, "lxml", parse_only=JBIS_BMS_STRAINER)
            inner = soup.find("div", class_="data-7__inner")
            if not inner:
                return None

            aei_values: list[float] = []
            for row in inner.find_all("div", recursive=False)[1:]:
                cells = row.find_all("div", recursive=False)
                if len(cells) >= 3:
                    try:
                        aei_values.append(float(cells[-1].get_text(strip=True)))
                    except ValueError:
                        continue
            return round(mean(aei_values), 4) if aei_values else None

        async def lookup_horse_aei(raw_name: str) -> tuple[str | None, float | None]:
            clean_query = re.sub(r"\([A-Z]{2,3}\)", "", raw_name).strip()
            search_html = await fetch(
                "https://www.jbis.jp/horse/result/",
                params={"sid": "horse", "keyword": clean_query},
            )
            if not search_html:
                return None, None

            jid = parse_jbisid(search_html, raw_name)
            if not jid:
                return None, None

            bms_html = await fetch(f"https://www.jbis.jp/horse/{jid}/sire/bms/")
            val = parse_aei(bms_html) if bms_html else None
            return jid, val

        try:
            jbisid, aei = await lookup_horse_aei(horse_name)
            if not jbisid:
                return horse_id, "", None, None, None

            parent_aei: float | None = None
            if sire_name:
                norm_sire = normalize_name(sire_name)
                if norm_sire in sire_cache:
                    parent_aei = sire_cache[norm_sire]
                else:
                    _, parent_aei = await lookup_horse_aei(sire_name)
                    sire_cache[norm_sire] = parent_aei

            return horse_id, jbisid, aei, parent_aei, None
        except Exception as e:
            return horse_id, "", None, None, f"{horse_id}\t{horse_name}\t{e}\n"


async def main(db_path: str = "horses.db") -> None:
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"{db_path} not found. Run netkeiba.py first.")

    conn = get_connection(db_path=db_path)
    total, remaining = fetch_remaining_jbis(conn)
    done_initial = total - len(remaining)
    print(f"Done: {done_initial:,} | Remaining: {len(remaining):,}")

    if not remaining:
        conn.close()
        return

    semaphore = asyncio.Semaphore(CONCURRENCY)
    # Cache, some horses are crazy and sire like a billion other horses
    # so they show up multiple times as a sire.
    sire_cache: dict[str, float | None] = {}
    completed = 0

    try:
        for i in range(0, len(remaining), 100):
            batch = remaining[i : i + 100]
            tasks = [
                parse(semaphore, hid, hname, sname, sire_cache)
                for hid, hname, sname in batch
            ]
            results = await asyncio.gather(*tasks)

            updates: list[tuple[str, float | None, float | None, str]] = []
            for horse_id, jbisid, aei, parent_aei, err_line in results:
                completed += 1
                if err_line:
                    print(f"[ERROR] {err_line.strip()}")
                    with open("failed_jbis.txt", "a", encoding="utf-8") as err_f:
                        err_f.write(err_line)
                else:
                    updates.append((jbisid, aei, parent_aei, horse_id))

            update_batch(conn, updates)
            print(f"Progress: {done_initial + completed:,} / {total:,}")
    finally:
        await close_session()
        conn.close()


if __name__ == "__main__":
    asyncio.run(main())
