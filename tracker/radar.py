"""Read only matching internships from job_radar's public daily release."""
import gzip
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
from .http import request_json

RELEASE = 'https://api.github.com/repos/lijiaqi-AI-Product-Manager/job_radar/releases/tags/data-latest'
ASSET = 'https://github.com/lijiaqi-AI-Product-Manager/job_radar/releases/download/data-latest/jobs.db.gz'


def archive(root):
    meta = next(v for v in request_json(RELEASE)['assets'] if v['name'] == 'jobs.db.gz')
    digest = meta['digest'].removeprefix('sha256:')
    size = meta['size']
    if not re.fullmatch('[a-f0-9]{64}', digest) or not 0 < size <= 512_000_000:
        raise ValueError('Unexpected release size or checksum')
    cache = root / 'data/radar'
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / 'current.sqlite3'
    marker = cache / 'current.sha256'
    if path.exists() and marker.exists() and marker.read_text() == digest:
        return path
    with tempfile.TemporaryDirectory(dir=cache) as td:
        tmp = Path(td)
        step = 1024 * 1024
        def fetch(start):
            end = min(start + step, size) - 1
            req = Request(ASSET, headers={'Range':f'bytes={start}-{end}'})
            with urlopen(req, timeout=45) as r:
                if r.status != 206 or r.headers['Content-Range'] != f'bytes {start}-{end}/{size}':
                    raise RuntimeError('Release changed or range download unavailable')
                chunk = r.read(end-start+2)
            if len(chunk) != end-start+1:
                raise RuntimeError('Incomplete release download')
            (tmp / str(start)).write_bytes(chunk)
        offsets = range(0, size, step)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(fetch, offsets))
        sha = hashlib.sha256()
        with (tmp/'jobs.gz').open('wb') as out:
            for start in offsets:
                chunk = (tmp/str(start)).read_bytes()
                sha.update(chunk)
                out.write(chunk)
                (tmp/str(start)).unlink()
        if sha.hexdigest() != digest:
            raise ValueError('Release checksum mismatch; retry later')
        total = 0
        with gzip.open(tmp/'jobs.gz','rb') as src, (tmp/'jobs.db').open('wb') as out:
            for chunk in iter(lambda: src.read(1<<20), b''):
                total += len(chunk)
                if total > 2_000_000_000:
                    raise ValueError('Unpacked release too large')
                out.write(chunk)
        os.replace(tmp/'jobs.db',path)
        marker.write_text(digest)
    return path


def internships(source, root):
    aliases = source['companies']
    placeholders = ','.join('?' for _ in aliases)
    with closing(sqlite3.connect(archive(root).as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        rows = db.execute(f'''SELECT j.id,j.title,j.cities,j.url,j.last_seen FROM job j JOIN company c
            ON c.id=j.company_id WHERE c.name COLLATE NOCASE IN ({placeholders})
            AND j.recruit_type='intern' AND j.closed_at IS NULL
            AND (nullif(j.apply_end,'') IS NULL OR substr(j.apply_end,1,10)>=?)
            ORDER BY j.last_seen DESC,j.id''', [*aliases,date.today().isoformat()])
        return [dict(id=i,title=t,location='、'.join(json.loads(c)),url=u,last_seen=seen)
                for i,t,c,u,seen in rows if u.startswith('https://')]
