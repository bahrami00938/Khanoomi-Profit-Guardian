"""Local review notebook only; never updates financial source files."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path

STATUSES=['بررسی‌نشده','در حال بررسی','بسته‌شده']

@contextmanager
def connect(path):
    db=sqlite3.connect(Path(path),timeout=10)
    db.execute('CREATE TABLE IF NOT EXISTS reviews (order_id INTEGER PRIMARY KEY,status TEXT NOT NULL,note TEXT NOT NULL,owner TEXT NOT NULL,updated_at TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT,order_id INTEGER,status TEXT,note TEXT,owner TEXT,updated_at TEXT)')
    try:
        with db:
            yield db
    finally:
        db.close()

def save_review(path,order_id,status,note,owner):
    if type(order_id) is not int or order_id<=0:raise ValueError('کد سفارش نامعتبر است.')
    if status not in STATUSES:raise ValueError('وضعیت معتبر نیست.')
    if not isinstance(note,str) or len(note)>2000 or not isinstance(owner,str) or len(owner)>100:raise ValueError('یادداشت یا مسئول نامعتبر است.')
    if status=='بسته‌شده' and not note.strip():raise ValueError('برای بستن مورد، نتیجه بررسی را بنویسید.')
    values=(order_id,status,note.strip(),owner.strip(),datetime.now(timezone.utc).isoformat())
    with connect(path) as db:
        db.execute('INSERT INTO events(order_id,status,note,owner,updated_at) VALUES(?,?,?,?,?)',values)
        db.execute('INSERT INTO reviews VALUES(?,?,?,?,?) ON CONFLICT(order_id) DO UPDATE SET status=excluded.status,note=excluded.note,owner=excluded.owner,updated_at=excluded.updated_at',values)

def read_reviews(path,history=False):
    if not Path(path).exists():return []
    with connect(path) as db:
        db.row_factory=sqlite3.Row
        return [dict(r) for r in db.execute('SELECT * FROM events ORDER BY id DESC' if history else 'SELECT * FROM reviews ORDER BY updated_at DESC')]
