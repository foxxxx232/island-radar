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
        self.chart.update(fetched_at='2026-12-31T02:00:00Z')
        self.chart['countries']['tw']['grossing'] = [dict(id='2', rank=37, release_date='2026-12-25',
                                                        title='測試遊戲', publisher='Other')]
        rows = self.run_build({})['games']
        self.assertEqual(len(rows), 2)
        self.assertFalse(rows[1]['focus'])

    def test_small_apps_stay_out_across_import_paths(self):
        excluded = [('6839877759', 'Bakso Life'), ('6813079661', 'Soccer Kickoff League')]
        self.chart.update(fetched_at='2026-12-31T02:00:00Z')
        for ident, title in excluded:
            self.snapshot['items'].append(dict(self.snapshot['items'][0], id=ident, game=title))
            self.chart['countries']['tw']['grossing'].append(
                dict(id=ident, title=title, publisher='Other', rank=3, release_date='2026-12-15'))
        rows = self.run_build(self.details)['games']
        self.assertEqual([g['app_id'] for g in rows], ['1'])

    def test_store_availability_and_free_rank_alone_are_insufficient(self):
        self.snapshot['items'].append(dict(self.snapshot['items'][0], id='2', game='小小世界', publisher='Other'))
        self.chart['countries']['tw']['free'] = [
            dict(id='3', title='迷你模擬', rank=1, publisher='Other', release_date='2026-12-25')]
        self.intel['preorders'].append(dict(game='未審核', status='媒體預約線索（待複核）',
                                            source='巴哈姆特', url='https://example.com', regions=['tw']))
        prev = {'games': [dict(game='舊版殘留', app_id='4', chart_release=True,
                               ios_release_date='2026-12-20', publisher='Other')]}
        result = self.run_build(self.details, prev)
        self.assertEqual([g['app_id'] for g in result['games']], ['1'])
        self.assertEqual(result['qimai_count'], 1)

    def test_local_report_and_chart_evidence(self):
        self.intel['preorders'].append(dict(game='新遊戲', status='台灣事前預約', source='巴哈姆特 GNN',
                                            url='https://example.com', regions=['tw']))
        self.chart.update(fetched_at='2026-12-31T02:00:00Z')
        self.chart['countries']['tw']['grossing'] = [
            dict(id='3', title='熱門', rank=12, publisher='Other', release_date='2026-12-25')]
        prev = self.run_build(self.details)
        self.chart['countries']['tw']['grossing'] = []
        rows = self.run_build({}, prev, '2027-01-01')['games']
        self.assertEqual({g['game'] for g in rows}, {'新遊戲','測試遊戲','熱門'})
        self.assertIn('第 12 名', next(g['selection_reason'] for g in rows if g['game']=='熱門'))

    def test_grossing_cutoff_and_expiry(self):
        self.chart.update(fetched_at='2026-12-31T02:00:00Z')
        for rank in (100, 101):
            game = dict(id=str(rank), title=f'遊戲{rank}', publisher='Other', rank=rank,
                        release_date='2026-12-30')
            self.chart['countries']['tw']['grossing'].append(game)
        prev = self.run_build({})
        self.assertEqual({g['app_id'] for g in prev['games']}, {'1', '100'})
        self.chart['countries']['tw']['grossing'] = []
        later = self.run_build({}, prev, '2027-04-01')
        self.assertEqual([g['app_id'] for g in later['games']], ['1'])

    def test_current_snapshot_coverage(self):
        snapshot, feed = read('qimai-tw'), read('calendar')
        ids = [g['app_id'] for g in feed['games'] if g.get('app_id')]
        self.assertEqual(len(ids), len(set(ids)))
        included = {g['app_id'] for g in feed['games'] if g.get('qimai_date')}
        self.assertTrue(included <= {g['id'] for g in snapshot['items']})
        self.assertEqual(feed['qimai_count'], len(included))
        self.assertFalse({'6839877759','6813079661'} & set(ids))
        self.assertTrue(all(g.get('selection_reason') for g in feed['games']))


if __name__ == '__main__':
    unittest.main()
