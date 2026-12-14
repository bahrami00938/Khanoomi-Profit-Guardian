"""Review state for generic alerts, isolated from orders and financial files."""
import sqlite3
from contextlib import closing
from pathlib import Path
from datetime import datetime,timezone

STATUSES=['بررسی‌نشده','در حال بررسی','تأییدشده','ردشده']

def read_reviews(path):
    path=Path(path)
    if not path.exists():return {}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        return {(r['alert_id'],r['evidence_hash']):dict(r) for r in db.execute('SELECT * FROM item_reviews')}

def save_review(path,alert_id,evidence_hash,status,note='',owner=''):
    for key in (alert_id,evidence_hash):
        if not isinstance(key,str) or len(key)!=64 or any(c not in '0123456789abcdef' for c in key):raise ValueError('شناسهٔ هشدار نامعتبر است.')
    if status not in STATUSES:raise ValueError('وضعیت نامعتبر است.')
    if not isinstance(note,str) or len(note)>2000 or not isinstance(owner,str) or len(owner)>100:raise ValueError('یادداشت یا مسئول نامعتبر است.')
    if status in ('تأییدشده','ردشده') and not note.strip():raise ValueError('برای تأیید یا رد، دلیل بررسی را بنویسید.')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    now=datetime.now(timezone.utc).isoformat();values=(alert_id,evidence_hash,status,note.strip(),owner.strip(),now)
    with closing(sqlite3.connect(path,timeout=10)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS item_reviews (alert_id TEXT NOT NULL,evidence_hash TEXT NOT NULL,status TEXT NOT NULL,note TEXT NOT NULL,owner TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(alert_id,evidence_hash))')
        db.execute('CREATE TABLE IF NOT EXISTS item_review_events (id INTEGER PRIMARY KEY AUTOINCREMENT,alert_id TEXT,evidence_hash TEXT,status TEXT,note TEXT,owner TEXT,updated_at TEXT)')
        db.execute('INSERT INTO item_reviews VALUES(?,?,?,?,?,?) ON CONFLICT(alert_id,evidence_hash) DO UPDATE SET status=excluded.status,note=excluded.note,owner=excluded.owner,updated_at=excluded.updated_at',values)
        db.execute('INSERT INTO item_review_events(alert_id,evidence_hash,status,note,owner,updated_at) VALUES(?,?,?,?,?,?)',values)

def attach_reviews(alerts,path):
    f=alerts.copy();reviews=read_reviews(Path(path).resolve())
    f['status']=[reviews.get((r.alert_id,r.evidence_hash),{}).get('status',STATUSES[0]) for r in f.itertuples()]
    return f
