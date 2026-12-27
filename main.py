"""Parse exam listings and checkpoint complete pages. Never download the linked PDFs."""

import argparse
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

ENDPOINT = "https://exam.naer.edu.tw/searchResult.php"
FIELDS = ("縣市", "學校名稱", "年級", "學年度", "領域/群科", "科目", "種類", "版本", "點閱率")
FORM = {
    "orderBy": "lastest", "selCategory": "0", "selTech": "0",
    "chkClass[]": ["15", "16", "17"], "keyword": "", "selCountry": "",
    "selYear": "", "selTerm": "", "selType": "", "selPublisher": "",
}


def link_from(cell):
    anchor = cell.find("a", href=True)
    href = anchor["href"].strip() if anchor else ""
    if not href:
        return None
    url = urljoin(ENDPOINT, href)
    if href.startswith("#") or urlsplit(url).scheme not in {"http", "https"}:
        raise ValueError("unrecognized download link")
    return url


def parse_page(html, page):
    """An unrecognized listing must not be checkpointed as a successful page."""
    records = []
    soup = BeautifulSoup(html, "html.parser")
    for table in soup.find_all("table"):
        rows = [
            row.find_all("td", recursive=False)
            for row in table.find_all("tr")
            if row.find_parent("table") is table and not row.find("tr")
        ]
        if not any(len(cells) >= 11 for cells in rows):
            continue
        for number, cells in enumerate(rows, 1):
            if not cells:
                continue
            city = cells[0].get_text(strip=True)
            if "回首頁" in city or "版權所有" in city or city == "縣市":
                continue
            if len(cells) < 11:
                raise ValueError(f"row {number} has only {len(cells)} columns")
            paper, answer = map(link_from, cells[9:11])
            if not (paper or answer):
                raise ValueError(f"row {number} has no download link")
            record = {field: cell.get_text(strip=True) for field, cell in zip(FIELDS, cells)}
            record.update({"下載試卷": paper, "下載答案": answer, "page": page})
            records.append(record)
    if not records:
        raise ValueError("no valid exam rows, check the page number and HTML layout")
    return records


def fetch_page(page):
    response = requests.post(
        ENDPOINT, data={**FORM, "page": page},
        headers={"Referer": ENDPOINT, "Accept-Language": "zh-TW,zh;q=0.9"},
        timeout=(5, 30),
    )
    response.raise_for_status()
    return parse_page(response.content.decode("utf-8-sig"), page)


def read_pages(output):
    if not output.exists():
        return {}
    rows = json.loads(output.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list):
        raise ValueError(f"{output} must contain a JSON list")
    pages = {}
    for i, row in enumerate(rows, 1):
        key = str(row.get("page", "")) if isinstance(row, dict) else ""
        if not key.isdecimal() or int(key) < 1 or not ("下載試卷" in row or "下載答案" in row):
            raise ValueError(f"invalid exam record {i} in {output}")
        pages.setdefault(int(key), []).append(row)
    return pages


def save_pages(output, pages):
    # Same filesystem so readers see either the last checkpoint or the complete new one.
    stream = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=output.parent, delete=False
    )
    temp = Path(stream.name)
    try:
        with stream:
            rows = [row for page in sorted(pages) for row in pages[page]]
            json.dump(rows, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def collect(start, end, output, delay=1.0, refresh=False):
    pages = read_pages(output)
    fetched = 0
    for page in range(start, end + 1):
        if page in pages and not refresh:
            continue
        if fetched:
            time.sleep(delay)
        try:
            pages[page] = fetch_page(page)
            save_pages(output, pages)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"page {page} could not be saved, stopped here: {exc}") from exc
        fetched += 1
        print(f"page {page} saved ({len(pages[page])} records)", file=sys.stderr)
    print(f"{fetched} pages saved to {output}", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="preview one saved HTML page without network access")
    parser.add_argument("--page", type=int, help="page number for --html (default 1)")
    parser.add_argument("--start-page", type=int, help="first online page (default 1)")
    parser.add_argument("--end-page", type=int, help="last online page, inclusive")
    parser.add_argument("--output", type=Path, help="online checkpoint (default data.json)")
    parser.add_argument("--refresh", action="store_true", help="replace existing pages in this range")
    parser.add_argument("--delay", type=float, default=1, help="seconds between requests")
    args = parser.parse_args(argv)
    if args.html is not None:
        if args.end_page is not None or args.start_page is not None or args.refresh or args.output:
            parser.error("--html writes a preview to stdout, use --page to label the input")
        page = 1 if args.page is None else args.page
        if page < 1:
            parser.error("--page must be positive")
        rows = parse_page(args.html.read_text(encoding="utf-8-sig"), page)
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    start = 1 if args.start_page is None else args.start_page
    if args.page is not None or args.end_page is None or not 1 <= start <= args.end_page:
        parser.error("use --html FILE for preview or a positive --end-page for online collection")
    if not math.isfinite(args.delay) or args.delay < 0:
        parser.error("--delay must be finite and nonnegative")
    collect(start, args.end_page, args.output or Path("data.json"), args.delay, args.refresh)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"error: {error}")
