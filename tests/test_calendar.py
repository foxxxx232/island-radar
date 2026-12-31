"""Regression tests for the release feed. These use no network."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_calendar import build, read


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.chart = {'countries': {'tw': {'free': [], 'grossing': []}}}
        self.intel = {'preorders': [], 'publisher_watch': [
            {'brand': '觀察名單', 'entities': [{'name': 'Studio Ltd.'}]}]}
        self.snapshot = {'url': 'https://www.qimai.cn/', 'observed_on': '2026-12-31',
                         'items': [dict(game='測試遊戲', id='1', publisher='Studio Ltd',
                                        icon='', date='2027-01-01')]}
        self.details = {'1': dict(releaseDate='2027-01-03T08:00:00Z')}

    def run_build(self, details, prev=None, day='2026-12-31'):
        return build(self.intel, self.chart, self.snapshot, prev or {}, date.fromisoformat(day), details)

    def test_one_record_per_id(self):
        self.intel['preorders'].append(dict(game='測試遊戲', ios_url='https://apps.apple.com/tw/app/id1',
                                            registration_date='2026-11-06', regions=['hk']))
        rows = self.run_build(self.details)['games']
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['regions'], ['hk', 'tw'])
        self.assertEqual(row['registration_date'], '2026-11-06')
        self.assertEqual(row['qimai_date'], '2027-01-01')
        self.assertEqual(row['ios_expected_date'], '2027-01-03')
        self.assertIn('测试游戏', row['simplified'])
        self.assertTrue(row['focus'])

    def test_stale_estimate_is_not_proof_of_launch(self):
        prev = self.run_build(self.details)
        row = self.run_build({}, prev, '2027-01-08')['games'][0]
        self.assertEqual(row['ios_expected_date'], '2027-01-03')
        self.assertNotIn('ios_release_date', row)
        row = self.run_build(self.details, prev, '2027-01-08')['games'][0]
        self.assertEqual(row['ios_release_date'], '2027-01-03')
        self.assertNotIn('launch_date', row)
        self.assertNotIn('ios_expected_date', row)

    def test_duplicate_titles_different_ids(self):
        self.snapshot['items'].append(dict(self.snapshot['items'][0], id='2', publisher='Other'))
        rows = self.run_build({})['games']
        self.assertEqual(len(rows), 2)
        self.assertFalse(rows[1]['focus'])

    def test_current_snapshot_coverage(self):
        snapshot, feed = read('qimai-tw'), read('calendar')
        ids = [g['app_id'] for g in feed['games'] if g.get('app_id')]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual({g['app_id'] for g in feed['games'] if g.get('qimai_date')},
                         {g['id'] for g in snapshot['items']})
        self.assertEqual(feed['qimai_count'], len(snapshot['items']))


if __name__ == '__main__':
    unittest.main()
