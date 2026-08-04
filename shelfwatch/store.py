from dataclasses import astuple
from datetime import datetime, timezone
import sqlite3


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY, collected TEXT NOT NULL,
            pages INTEGER NOT NULL, complete INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS books (
            run_id INTEGER REFERENCES runs(id), url TEXT, title TEXT,
            price_pence INTEGER, stars INTEGER, availability TEXT,
            PRIMARY KEY (run_id, url)
        );
        CREATE INDEX IF NOT EXISTS books_by_url ON books(url, run_id);
        CREATE TABLE IF NOT EXISTS product_details (
            run_id INTEGER, url TEXT, upc TEXT NOT NULL, category TEXT NOT NULL,
            quantity INTEGER NOT NULL, PRIMARY KEY (run_id,url),
            FOREIGN KEY (run_id,url) REFERENCES books(run_id,url)
        );
    """)
    return db


def save(db, books, pages, complete, details=None):
    with db:
        run = db.execute("INSERT INTO runs(collected,pages,complete) VALUES(?,?,?)",
                         (datetime.now(timezone.utc).isoformat(timespec="seconds"), pages, complete)).lastrowid
        db.executemany("INSERT INTO books VALUES(?,?,?,?,?,?)", ((run, *astuple(b)) for b in books))
        if details:
            db.executemany("INSERT INTO product_details VALUES(?,?,?,?,?)",
                           ((run, url, *values) for url, values in details.items()))
    return run


def observations(db, run):
    return [dict(b) for b in db.execute("""
        SELECT b.*, d.quantity, d.category, d.upc FROM books b
        LEFT JOIN product_details d USING (run_id,url)
        WHERE b.run_id=? ORDER BY b.title,b.url
    """, (run,))]


def rows(db, run):
    return [dict(b) for b in db.execute(
        "SELECT url,title,price_pence,stars,availability FROM books WHERE run_id=? ORDER BY title,url", (run,))]


def latest(db, count):
    runs = db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (count,)).fetchall()
    if len(runs) < count:
        raise ValueError(f"This command needs {count} saved snapshot(s). Run 'shelfwatch crawl' first.")
    return runs
