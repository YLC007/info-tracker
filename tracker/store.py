import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.executescript('''
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS snapshots(
      id INTEGER PRIMARY KEY, time TEXT NOT NULL, kind TEXT NOT NULL,
      source TEXT NOT NULL, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS latest(
      kind TEXT NOT NULL, source TEXT NOT NULL, item_id TEXT NOT NULL,
      body TEXT NOT NULL, PRIMARY KEY(kind,source,item_id));
    CREATE TABLE IF NOT EXISTS events(
      id INTEGER PRIMARY KEY, time TEXT NOT NULL, kind TEXT NOT NULL,
      source TEXT NOT NULL, event TEXT NOT NULL, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS runs(
      id INTEGER PRIMARY KEY, time TEXT NOT NULL, source TEXT NOT NULL,
      success INTEGER NOT NULL, message TEXT NOT NULL);
    ''')
    return db


def record(db, kind, source, items):
    now = datetime.now(timezone.utc).isoformat()
    events = []
    with db:
        db.execute('INSERT INTO snapshots(time,kind,source,body) VALUES(?,?,?,?)',
                   (now, kind, source, json.dumps(items, ensure_ascii=False)))
        for item in items:
            old = db.execute('SELECT body FROM latest WHERE kind=? AND source=? AND item_id=?',
                             (kind, source, item['id'])).fetchone()
            previous = json.loads(old[0]) if old else None
            event = None
            if kind == 'jobs':
                event = 'first_seen' if previous is None else ('updated' if previous != item else None)
            elif item.get('available'):
                if previous is None:
                    event = 'first_price'
                elif not previous.get('available'):
                    event = 'available_again'
                elif item['currency'] != previous['currency']:
                    event = 'currency_changed'
                elif Decimal(item['total']) != Decimal(previous['total']):
                    event = 'price_changed'
            elif previous is None or previous.get('available'):
                event = 'no_offer'
            if event:
                body = {'before': previous, 'after': item}
                db.execute('INSERT INTO events(time,kind,source,event,body) VALUES(?,?,?,?,?)',
                           (now, kind, source, event, json.dumps(body, ensure_ascii=False)))
                events.append({'source': source, 'event': event, **body})
            db.execute('INSERT OR REPLACE INTO latest VALUES(?,?,?,?)',
                       (kind, source, item['id'], json.dumps(item, ensure_ascii=False)))
    return events
