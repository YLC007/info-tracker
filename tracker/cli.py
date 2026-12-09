import argparse
import fcntl
import json
import os
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .sources import load_jobs, flights, signature, trip_configs
from .store import connect, record


@contextmanager
def lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Another collector is running') from None
        try:
            yield
        finally:
            fcntl.flock(file, fcntl.LOCK_UN)


def run(config, root, task):
    dbpath = root / config.get('database', 'data/tracker.sqlite3')
    from .word_report import write_report
    results = []
    failures = 0
    with lock(dbpath.with_suffix('.lock')):
        db = connect(dbpath)
        try:
            sources = []
            if task in ('jobs', 'all'):
                for source in config.get('jobs', []):
                    if source.get('enabled', True):
                        # A new filter creates a separate baseline.
                        sources.append(('jobs', source['name'] + ':' + signature(source),
                                        lambda s=source: load_jobs(s, root)))
            if task in ('flights', 'all') and config.get('flights', {}).get('enabled', False):
                for trip in trip_configs(config['flights']):
                    if trip.get('provider','serpapi') == 'public_page':
                        from .public_fares import public_fare
                        for origin in trip['origins']:
                            name = 'google-page:' + origin + ':' + trip['departure_date']
                            sources.append(('flights', name, lambda t=trip,o=origin: public_fare(t,o)))
                    else:
                        sources.append(('flights', 'google-flights:' + str(trip.get('departure_date')),
                                        lambda t=trip: flights(t)))
            if task in ('flights', 'all') and config.get('demo_flights'):
                sources.append(('flights', 'DEMO', lambda: json.loads((root / config['demo_flights']).read_text())))
            if not sources:
                raise ValueError('No enabled sources for this task; configure live inputs first')
            for kind, name, fetch in sources:
                items, changes = [], []
                try:
                    items = fetch()
                    changes = record(db, kind, name, items)
                    message = '%d observations, %d changes' % (len(items), len(changes))
                    print(json.dumps({'source': name, 'status': 'ok', 'summary': message, 'changes': changes}, ensure_ascii=False))
                    success = 1
                except Exception as exc:
                    failures += 1
                    success = 0
                    # Errors are intentionally concise; do not persist credentials/response bodies.
                    message = str(exc) if type(exc) in (RuntimeError, ValueError) else type(exc).__name__ + ': check config, API response and schema'
                    print(json.dumps({'source': name, 'status': 'error', 'message': message}), file=sys.stderr)
                results.append(dict(kind=kind,name=name,items=items if success else [],
                                    changes=changes if success else [],error=None if success else message))
                with db:
                    db.execute('INSERT INTO runs(time,source,success,message) VALUES(?,?,?,?)',
                               (datetime.now(timezone.utc).isoformat(), name, success, message))
        finally:
            db.close()
    report = write_report(root, task, results, demo=bool(config.get('demo_flights')))
    print(json.dumps({'word_report':str(report)}, ensure_ascii=False))
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description='Flight and job change tracker')
    parser.add_argument('--config', default='config/local.json')
    sub = parser.add_subparsers(dest='command', required=True)
    collect = sub.add_parser('run')
    collect.add_argument('--task', choices=['all', 'flights', 'jobs'], default='all')
    sub.add_parser('report')
    args = parser.parse_args()
    try:
        path = Path(args.config).resolve()
        config = json.loads(path.read_text())
        root = (path.parent / config.get('root', '..')).resolve()
        if args.command == 'run':
            envfile = root / '.env'
            if not os.environ.get('SERPAPI_KEY') and envfile.is_file():
                for line in envfile.read_text().splitlines():
                    key, _, val = line.partition('=')
                    if key.strip() == 'SERPAPI_KEY' and val.strip():
                        os.environ['SERPAPI_KEY'] = val.strip().strip('"').strip("'")
            return run(config, root, args.task)
        db = connect(root / config.get('database', 'data/tracker.sqlite3'))
        try:
            # JSON output is easy to export without storing reports in Git.
            print(json.dumps([dict(zip(['id','time','kind','source','event','body'], (*row[:5],json.loads(row[5]))))
                              for row in db.execute('SELECT * FROM events ORDER BY id DESC LIMIT 100')], ensure_ascii=False, indent=2))
        finally:
            db.close()
        return 0
    except Exception as exc:
        print('Tracker failed (%s): check configuration and permissions' % type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
