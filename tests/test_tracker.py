import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tracker.store import connect, record
from tracker.sources import flights, load_jobs
from tracker.public_fares import best_quote
from tracker.cli import run
from tracker.sources import trip_configs
from datetime import date

class TrackingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = connect(self.root/'state')
        self.addCleanup(self.db.close)

    def test_three_night_window_across_year_end(self):
        trips = trip_configs({'date_mode':'next_three_days'}, date(2026,12,30))
        self.assertEqual([(t['departure_date'],t['return_date']) for t in trips],
                         [('2026-12-31','2027-01-03'),('2027-01-01','2027-01-04'),
                          ('2027-01-02','2027-01-05')])

    def test_public_quote_rejects_wrong_dates_currency_and_airport(self):
        date_label = 'Track prices from Shanghai to Singapore departing 2027-01-01 and returning 2027-01-04'
        def card(price, currency='Chinese yuan', airport='Shanghai Pudong International Airport'):
            return f'<div aria-label="From {price} {currency} round trip total. Leaves {airport} at 9 and arrives at Singapore Changi Airport at 15."></div>'
        page = f'<button aria-label="{date_label}"></button>' + card(100,'US dollars') + card(90,airport='Other') + card(2200)
        self.assertEqual(best_quote(page,'2027-01-01','2027-01-04','PVG')[0],2200)
        with self.assertRaises(ValueError):
            best_quote(page,'2027-01-02','2027-01-05','PVG')

    def test_price_transitions(self):
        base = dict(id='roundtrip', available=True, total='1200', currency='CNY')
        def events(**changes):
            return [e['event'] for e in record(self.db,'flights','provider',[{**base, **changes}])]
        self.assertEqual(events(), ['first_price'])
        self.assertEqual(events(total='1200.00'), [])
        self.assertEqual(events(total='1180'), ['price_changed'])
        self.assertEqual(events(available=False), ['no_offer'])
        self.assertEqual(events(), ['available_again'])

    @patch('tracker.sources.search')
    def test_roundtrip_comparison(self, search):
        search.return_value = {'best_flights':[{'price':1800,'flights':[]}],
                               'other_flights':[{'price':1200,'flights':[]}]}
        config = dict(origins=['PVG','SHA'], departure_date='2099-01-01',return_date='2099-01-04')
        a, = flights(config)
        self.assertEqual(a['total'], '1200')
        self.assertEqual(a['query']['type'], 1)
        b, = flights({**config, 'return_date':'2099-01-05'})
        self.assertNotEqual(a['id'],b['id'])

    @patch('tracker.sources.search')
    def test_job_company_and_pagination(self, search):
        row = dict(title='实习开发', location='上海', job_id='h1',company_name='Huawei',
                   apply_options=[{'link':'https://example.org/apply'}])
        search.side_effect = [{'jobs_results':[{**row,'company_name':'other'}],
                               'serpapi_pagination':{'next_page_token':'second'}},
                              {'jobs_results':[row]}]
        items = load_jobs(dict(type='job_search',companies=['Huawei'],query='华为 实习',pages=2),self.root)
        self.assertEqual([x['id'] for x in items],['h1'])
        self.assertEqual(search.call_args.args[0]['next_page_token'],'second')
        self.assertEqual(len(record(self.db,'jobs','Huawei',items)),1)
        self.assertEqual(record(self.db,'jobs','Huawei',items),[])

    def test_malformed_snapshot_preserves_jobs(self):
        path = self.root/'jobs.json'
        src = dict(name='jobs',type='file',path='jobs.json')
        config = dict(database='state',jobs=[src])
        path.write_text(json.dumps([dict(id='a',title='实习',location='上海',url='https://example.org')]))
        self.assertEqual(run(config,self.root,'jobs'),0)
        path.write_text('{}')
        self.assertEqual(run(config,self.root,'jobs'),1)
        self.assertEqual(self.db.execute('select count(*) from snapshots').fetchone()[0],1)
        self.assertEqual(self.db.execute('select count(*) from latest').fetchone()[0],1)
