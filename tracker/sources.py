import json
import os
import hashlib
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal
from pathlib import Path
from .http import request_json


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]


def extract(value, path):
    for key in path.split('.') if path else []:
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def load_jobs(source, root):
    """Only complete, explicit snapshots; no absence-as-closure inference."""
    if source['type'] == 'file':
        payload = json.loads((root / source['path']).read_text())
    elif source['type'] == 'radar':
        from .radar import internships
        payload = internships(source, root)
    elif source['type'] == 'job_search':
        payload = search_jobs(source)
    elif source['type'] == 'json_api':
        # Adapter intentionally requires a documented, complete snapshot endpoint.
        # Paginated endpoints must be aggregated upstream, not treated as a full list.
        if not source.get('complete_snapshot'):
            raise ValueError('json_api requires complete_snapshot=true; aggregate every page first')
        payload = request_json(source['url'], params=source.get('params'))
    else:
        raise ValueError('Unknown jobs source type')
    rows = extract(payload, source.get('items_path', ''))
    if not isinstance(rows, list) or (not rows and not source.get('allow_empty', False)):
        raise ValueError('Missing/empty jobs list; refusing to update baseline')
    fields = source.get('fields', {k:k for k in ('id', 'title', 'location', 'url')})
    result, seen = [], set()
    for row in rows:
        item = {k: str(extract(row, v)).strip() for k, v in fields.items()}
        if any(not item.get(k) or item[k] == 'None' for k in ('id', 'title', 'url')):
            raise ValueError('Job missing id/title/url')
        if not item['url'].startswith('https://'):
            raise ValueError('Job URL must use HTTPS')
        if item['id'] in seen:
            raise ValueError('Duplicate job ID in snapshot')
        seen.add(item['id'])
        if source.get('keywords') and not any(k.casefold() in item['title'].casefold() for k in source['keywords']):
            continue
        if source.get('cities') and not any(k in item.get('location', '') for k in source['cities']):
            continue
        result.append(item)
    return result


def search(params):
    key = os.environ.get('SERPAPI_KEY')
    if not key:
        raise ValueError('Set SERPAPI_KEY in the executor environment')
    payload = request_json('https://serpapi.com/search.json', params={**params, 'api_key': key})
    if payload.get('error') or payload.get('search_metadata', {}).get('status') != 'Success':
        raise RuntimeError('Search provider did not return success')
    return payload


def search_jobs(source):
    from urllib.parse import urlencode
    companies = {c.casefold() for c in source['companies']}
    query = {'engine':'google_jobs', 'q':source['query'], 'hl':'zh-cn'}
    items = {}
    for page in range(source.get('pages', 1)):
        result = search(query)
        rows = result['jobs_results']
        if not isinstance(rows, list):
            raise ValueError('Invalid job search response')
        for row in rows:
            if row['company_name'].strip().casefold() not in companies:
                continue
            jobid = row['job_id']
            url = next((a['link'] for a in row.get('apply_options', []) if a.get('link','').startswith('https://')),
                       row.get('share_link') or 'https://www.google.com/search?' + urlencode({'q':row['company_name']+' '+row['title']}))
            items[jobid] = dict(id=jobid, title=row['title'], location=row.get('location',''), url=url)
        token = result.get('serpapi_pagination', {}).get('next_page_token')
        if not token:
            break
        query['next_page_token'] = token
    return list(items.values())


def trip_configs(config, today=None):
    if config.get('date_mode') != 'next_three_days':
        return [config]
    today = today or datetime.now(ZoneInfo('Asia/Shanghai')).date()
    return [{**config, 'departure_date': str(today + timedelta(days=n)),
             'return_date': str(today + timedelta(days=n+3))} for n in (1, 2, 3)]


def flights(config):
    depart, back = (date.fromisoformat(config[k] or '') for k in ('departure_date', 'return_date'))
    if not datetime.now(ZoneInfo('Asia/Shanghai')).date() <= depart <= back:
        raise ValueError('Set future departure and return dates in order')
    query = dict(engine='google_flights', type=1, departure_id=','.join(config['origins']),
                 arrival_id='SIN', outbound_date=str(depart), return_date=str(back),
                 adults=config.get('adults',1), currency=config.get('currency','CNY'),
                 travel_class=1, stops=1 if config.get('non_stop') else 0, hl='en')
    result = search(query)
    groups = [result[k] for k in ('best_flights','other_flights') if k in result]
    if not groups or not all(isinstance(g,list) for g in groups):
        raise ValueError('Missing flight results')
    offers = [v for group in groups for v in group if v.get('price') is not None]
    item = dict(id=signature(query), query=query, available=bool(offers))
    if offers:
        best = min(offers, key=lambda r: Decimal(str(r['price'])))
        price = Decimal(str(best['price']))
        if not price.is_finite() or price <= 0:
            raise ValueError('Invalid fare')
        item.update(total=str(price), currency=query['currency'], outbound=best['flights'], offer_count=len(offers))
    elif any(groups):
        raise ValueError('No priced offers in response')
    return [item]
