"""Bounded requests; never log request credentials or response bodies on errors."""
import json
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def request_json(url, *, params=None, form=None):
    from urllib.parse import urlencode
    if not url.startswith('https://'):
        raise ValueError('Data APIs must use HTTPS')
    if params:
        url += ('&' if '?' in url else '?') + urlencode(params)
    data = urlencode(form).encode() if form is not None else None
    headers = {'User-Agent': 'InfoTracker/0.1', 'Accept': 'application/json'}
    if data:
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    return _fetch(Request(url, data=data, headers=headers))


def _fetch(req):
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as response:
                body = response.read(10_000_001)
                if len(body) > 10_000_000:
                    raise ValueError('API response too large')
                return json.loads(body)
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError('API HTTP status %s' % exc.code) from None
            delay = exc.headers.get('Retry-After', '')
            time.sleep(min(int(delay), 60) if delay.isdigit() else 2 ** attempt)
        except (URLError, TimeoutError):
            if attempt == 2:
                raise RuntimeError('API network failure') from None
            time.sleep(2 ** attempt)
