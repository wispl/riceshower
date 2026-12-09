import asyncio
import os
import re
import time
from collections import Counter

from bs4 import BeautifulSoup, SoupStrainer

from db import fetch_scraped_ids, get_connection, insert_batch
from session import CONCURRENCY, close_session, fetch


async def fetch_horseids(ids_file: str = "data/horseids.txt") -> list[str]:
    BASE_SEARCH_URL = (
        "https://en.netkeiba.com/db/horse/horse_list.html"
        "?word=&sire=&mare=&bms=&trainer=&owner=&breeder="
        "&sex%5B0%5D=1&under_age=none&over_age=none"
        "&grade%5B0%5D=4&grade%5B1%5D=3&grade%5B2%5D=2"
        "&prize_min=&prize_max=&shozoku%5B1%5D=1&shozoku%5B2%5D=2"
        "&sort=prize&submit=&page=1"
    )

    seen: set[str] = set()
    ordered_ids: list[str] = []
    page = 1

    while True:
        page_url = re.sub(r"&page=\d+", f"&page={page}", BASE_SEARCH_URL)
        html = await fetch(page_url)
        if not html:
            break

        soup = BeautifulSoup(html, "lxml")
        page_ids: list[str] = []
        for a in soup.select("ul.BreederList li.fc > a[href*='/db/horse/']"):
            m = re.search(r"/db/horse/([0-9a-zA-Z]+)/?$", a["href"])
            if m:
                hid = m.group(1)
                if hid not in seen:
                    seen.add(hid)
                    page_ids.append(hid)

        if not page_ids:
            print(f"Stopped at page {page}: no new horse IDs found.")
            break

        ordered_ids.extend(page_ids)

        if page % 25 == 0:
            with open(ids_file, "w", encoding="utf-8") as f:
                f.write("\n".join(ordered_ids))
            print(f"Page {page}: collected {len(ordered_ids):,} horses so far...")

        page += 1

    with open(ids_file, "w", encoding="utf-8") as f:
        f.write("\n".join(ordered_ids))
    print(f"Done! Total unique horses: {len(ordered_ids):,}")
    return ordered_ids


async def parse(
    semaphore: asyncio.Semaphore,
    horse_id: str,
) -> tuple[str, dict | None, str | None]:
    PROFILE_STRAINER = SoupStrainer(["div", "h1", "span", "th", "td"])
    RESULT_STRAINER = SoupStrainer(["th", "td", "tr"])

    async with semaphore:

        def parse_profile(html: str) -> dict:
            soup = BeautifulSoup(html, "lxml", parse_only=PROFILE_STRAINER)

            title_el = soup.select_one("div.Name h1")
            horse_name = title_el.get_text(strip=True) if title_el else None

            barn_el = soup.find("span", class_="Barn03")
            barn = barn_el.get_text(strip=True) if barn_el else None

            foaled_th = soup.find("th", string="Foaled")
            gen_el = foaled_th.find_next_sibling("td") if foaled_th else None
            generation = gen_el.get_text(strip=True)[-4:] if gen_el else None

            sire_td = soup.find("td", class_="Sire")
            sire_el = sire_td.find("a") if sire_td else None
            sire_name = sire_el.get_text(strip=True) if sire_el else None
            sire_match = (
                re.search(r"/horse/(\w+)/", sire_el["href"]) if sire_el else None
            )
            sire_id = sire_match.group(1) if sire_match else None

            return {
                "horse_name": horse_name,
                "generation": generation,
                "barn": barn,
                "sire_id": sire_id,
                "sire_name": sire_name,
            }

        def parse_results(html: str) -> dict:
            races_soup = BeautifulSoup(html, "lxml", parse_only=RESULT_STRAINER)

            record_th = races_soup.find("th", string="Race Record")
            td_text = (
                record_th.find_next_sibling("td").get_text(strip=True)
                if record_th
                else ""
            )
            m = re.search(
                r"(\d+)\s+wins?\s*/\s*(\d+)\s+starts?", td_text, re.IGNORECASE
            )
            if not m:
                print(f"Unmatched td_text for {horse_id}: {td_text!r}")
                wins, starts = 0, 1
            else:
                wins, starts = map(int, m.groups())

            win_grades: Counter[str] = Counter()
            for tr in races_soup.find_all("tr"):
                if not tr.find("td", class_="cel_opacity", recursive=False):
                    continue
                badge = tr.find("span", class_="Icon_GradeType")
                if badge:
                    grade = badge.get_text(strip=True)
                    if grade in {"G1", "G2", "G3"}:
                        cols = tr.find_all("td", recursive=False)
                        if len(cols) > 3 and cols[3].get_text(strip=True) == "1":
                            win_grades[grade] += 1

            return {
                "win_rate": wins / starts,
                "G1": win_grades["G1"],
                "G2": win_grades["G2"],
                "G3": win_grades["G3"],
            }

        try:
            # Fetch profile and race results concurrently for this horse
            profile_html, results_html = await asyncio.gather(
                fetch(f"https://en.netkeiba.com/db/horse/{horse_id}/"),
                fetch(f"https://en.netkeiba.com/db/horse/result/{horse_id}/"),
            )
            if not profile_html or not results_html:
                return horse_id, None, f"{horse_id}\t404 Not Found\n"

            record = {
                "horse_id": horse_id,
                **parse_profile(profile_html),
                **parse_results(results_html),
            }
            return horse_id, record, None
        except Exception as e:
            return horse_id, None, f"{horse_id}\t{e}\n"


async def main(
    ids_file: str = "data/horseids.txt",
    db_path: str = "data/horses.db",
) -> None:
    conn = get_connection(db_path=db_path)
    try:
        if os.path.exists(ids_file):
            with open(ids_file, encoding="utf-8") as f:
                horse_ids = [line.strip() for line in f if line.strip()]
        else:
            horse_ids = await fetch_horseids(ids_file)

        done_ids = fetch_scraped_ids(conn)
        remaining = [hid for hid in horse_ids if hid not in done_ids]
        print(f"Done: {len(done_ids):,} | Remaining: {len(remaining):,}")

        if not remaining:
            return

        semaphore = asyncio.Semaphore(CONCURRENCY)
        start_time = time.monotonic()
        completed = 0

        for i in range(0, len(remaining), 100):
            batch = remaining[i : i + 100]
            tasks = [parse(semaphore, hid) for hid in batch]
            results = await asyncio.gather(*tasks)

            records: list[dict] = []
            for hid, record, err_line in results:
                completed += 1
                if err_line:
                    print(f"[ERROR] {err_line.strip()}")
                    with open("failed_horses.txt", "a", encoding="utf-8") as err_f:
                        err_f.write(err_line)
                elif record is not None:
                    records.append(record)

            insert_batch(conn, records)
            print(f"Progress: {len(done_ids) + completed:,} / {len(horse_ids):,}")
    finally:
        await close_session()
        conn.close()


if __name__ == "__main__":
    asyncio.run(main())
