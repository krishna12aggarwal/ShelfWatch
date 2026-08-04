import argparse
from contextlib import closing
import csv
import json
import math
from pathlib import Path
import sqlite3
import sys

import requests

from .crawler import crawl
from .report import write_report
from .store import connect, latest, observations, rows, save


def money(pence):
    return f"{pence // 100}.{pence % 100:02d}"


def compare(db):
    current, previous = latest(db, 2)
    old = {b["url"]: b for b in observations(db, previous["id"])}
    new = {b["url"]: b for b in observations(db, current["id"])}
    print(f"Snapshot {previous['id']} → {current['id']} ({previous['pages']} → {current['pages']} pages)")
    print(f"Only in newer snapshot: {len(new.keys() - old.keys())} | Only in older snapshot: {len(old.keys() - new.keys())}")
    changed = 0
    for url, b in new.items():
        if url not in old:
            continue
        edits = []
        for field in ("price_pence", "availability", "stars", "title", "quantity", "category", "upc"):
            before, after = old[url][field], b[field]
            if before is not None and after is not None and before != after:
                if field == "price_pence":
                    edits.append(f"price £{money(before)} → £{money(after)}")
                else:
                    edits.append(f"{field} {before} → {after}")
        if edits:
            print(f"{b['title']} | " + " | ".join(edits))
            changed += 1
    print(f"{changed} changed among {len(new.keys() & old.keys())} shared books.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="shelfwatch", description="Track the Books to Scrape catalog.")
    parser.add_argument("--db", type=Path, default=Path("shelfwatch.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("crawl", help="Collect and save a snapshot")
    scan.add_argument("--pages", type=int, default=3, help="Maximum pages (default 3)")
    scan.add_argument("--delay", type=float, default=1, help="Seconds between pages (minimum 1)")
    scan.add_argument("--details", action="store_true", help="Visit products for category, UPC and stock count")
    report = commands.add_parser("report", help="Create an interactive offline HTML report")
    report.add_argument("output", type=Path)
    report.add_argument("--run", type=int, help="Snapshot ID (default latest)")
    commands.add_parser("history", help="List saved snapshots")
    commands.add_parser("diff", help="Compare the two latest snapshots")
    export = commands.add_parser("export", help="Export latest snapshot to CSV or JSON")
    export.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        with closing(connect(args.db)) as db:
            if args.command == "crawl":
                if args.pages < 1 or not math.isfinite(args.delay) or args.delay < 1:
                    parser.error("--pages must be positive and --delay must be at least 1 second")
                details = {} if args.details else None
                books, pages, complete = crawl(args.pages, args.delay, lambda msg: print(msg, file=sys.stderr), details)
                print(f"Saved snapshot {save(db, books, pages, complete, details)} with {len(books)} books.")
            elif args.command == "history":
                for run in db.execute("""SELECT runs.*, COUNT(books.url) AS total FROM runs
                    LEFT JOIN books ON books.run_id=runs.id GROUP BY runs.id ORDER BY runs.id DESC"""):
                    scope = "full catalog" if run["complete"] else "page limit"
                    print(f"#{run['id']}  {run['collected']}  {run['total']} books  {run['pages']} pages  {scope}")
            elif args.command == "report":
                run = args.run if args.run is not None else latest(db, 1)[0]["id"]
                write_report(db, run, args.output)
                print(f"Created {args.output} for snapshot {run}")
            elif args.command == "diff":
                compare(db)
            else:
                records = rows(db, latest(db, 1)[0]["id"])
                for record in records:
                    record["price_gbp"] = money(record.pop("price_pence"))
                fmt = args.output.suffix.lower()
                if fmt not in (".csv", ".json"):
                    parser.error("output must end in .csv or .json")
                with args.output.open("x", encoding="utf-8", newline="") as out:
                    if fmt == ".csv":
                        writer = csv.DictWriter(out, fieldnames=records[0].keys())
                        writer.writeheader()
                        writer.writerows(records)
                    else:
                        json.dump(records, out, ensure_ascii=False, indent=2)
                        out.write("\n")
                print(f"Exported {len(records)} books to {args.output}")
    except (OSError, ValueError, sqlite3.Error, requests.RequestException) as exc:
        print(f"ShelfWatch: {exc}", file=sys.stderr)
        return 1
    return 0
