import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from docx import Document

from tracker.cli import run


class ReportTest(TestCase):
    def test_every_run_keeps_unchanged_jobs_and_reports_partial_failures(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'jobs.json').write_text(json.dumps([dict(id='A',title='运营实习生',location='上海',url='https://example.org/a')]))
            config = {'jobs':[{'name':'good','type':'file','path':'jobs.json'},
                              {'name':'missing','type':'file','path':'missing.json'}]}
            for status in ('首次发现','无变化'):
                before = set((root/'reports').glob('*.docx'))
                self.assertEqual(run(config,root,'jobs'),1)
                path, = set((root/'reports').glob('*.docx'))-before
                doc = Document(path)
                overview = '\n'.join(p.text for p in doc.paragraphs)
                self.assertIn('成功 1 项，失败 1 项', overview)
                self.assertIn('missing', overview)
                self.assertEqual(doc.tables[0].cell(1,2).text,status)
                self.assertEqual(doc.tables[0].cell(1,0).text,'运营实习生')
                self.assertTrue(any(r.is_external and r.target_ref=='https://example.org/a' for r in doc.part.rels.values()))
