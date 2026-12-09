import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tracker.store import connect, record
from tracker.sources import flights, load_jobs
from tracker.cli import run

class TrackingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = connect(self.root/'state')
        self.addCleanup(self.db.close)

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
