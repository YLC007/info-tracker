"""Prepare local-only credentials and the version-matched upstream schema."""
from pathlib import Path
import hashlib
import secrets
import os
import urllib.request

here = Path(__file__).resolve().parent
schema = here / 'upstream/tables.sql'
schema.parent.mkdir(exist_ok=True)
expected = '6fb3b764bd63a66e63f23c4cb6254a5cb277fa0db23bec14586935699fb60483'
data = schema.read_bytes() if schema.exists() else urllib.request.urlopen(
    'https://raw.githubusercontent.com/xuxueli/xxl-job/3.4.1/doc/db/tables_xxl_job.sql', timeout=30).read()
if hashlib.sha256(data).hexdigest() != expected:
    raise SystemExit('Unexpected schema checksum')
schema.write_bytes(data)
env = here / '.env'
if not env.exists():
    with open(env, 'x', opener=lambda p, f: os.open(p, f, 0o600)) as file:
        for name in ('MYSQL_PASSWORD','MYSQL_ROOT_PASSWORD','XXL_TOKEN'):
            file.write(f'{name}={secrets.token_hex(24)}\n')
(here.parent / 'data').mkdir(exist_ok=True)
print('Local settings ready')
