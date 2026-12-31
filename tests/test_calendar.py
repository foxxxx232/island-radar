"""Regression tests for the release feed. These use no network."""
import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_calendar import build, merge_play, read
import play_preorders as play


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


    @staticmethod
    def play_html(package, flag=1, publisher='Studio Ltd', title='測試遊戲', released=None):
        fields = [None] * 96
        fields[0] = [title]
        fields[10] = released
        fields[18] = [flag]
        fields[68] = [publisher, [None, '/store/apps/dev?id=987']]
        fields[72] = [[None, '預先註冊送道具']]
        fields[77] = [package]
        fields[79] = [[['角色扮演', None, 'GAME_ROLE_PLAYING']]]
        return "AF_initDataCallback({key: 'ds:5', hash: '7', data:" + json.dumps([[], [None, None, fields]]) + "});"

    def test_play_requires_actual_store_state_and_correct_package(self):
        package = 'tw.studio.game'
        page = self.play_html(package)
        parsed = play.parse_detail(package, page)
        self.assertEqual(parsed['gp_status'], 'preregister')
        self.assertIn('gl=TW', parsed['gp_url'])
        self.assertIsNone(play.parse_detail(package, 'Google Play 預先註冊'))
        self.assertIsNone(play.parse_detail('tw.other.game', page))
        self.assertIsNone(play.parse_detail(package, self.play_html(package, flag=0)))
        self.assertIsNone(play.parse_detail(package, self.play_html(package, released=['2026年9月17日'])))
        released = self.play_html(package, flag=2, released=['2026年9月17日'])
        self.assertEqual(play.parse_detail(package, released)['gp_status'], 'released')

    def test_search_does_not_merge_different_publishers_or_versions(self):
        feed = self.run_build(self.details)
        package = 'tw.studio.game'
        def get(url):
            if 'search?' in url:
                return ('<a href="/store/apps/details?id=tw.other.game">測試遊戲</a>'
                        '<a href="/store/apps/details?id=tw.studio.game"><span>測試遊戲</span></a>')
            if url == play.store_link('tw.other.game'):
                return self.play_html('tw.other.game', publisher='Unrelated')
            return self.play_html(package) if url == play.store_link(package) else ''
        pairs, records = play.collect(feed['games'], [], self.details, date(2026, 12, 31), get)
        self.assertEqual(pairs['1'], package)
        merge_play(feed, [], pairs, records)
        self.assertEqual(len(feed['games']), 1)
        row = feed['games'][0]
        self.assertEqual(row['gp_id'], package)
        self.assertEqual(row['ios_expected_date'], '2027-01-03')
        self.assertNotIn('gp_expected_date', row)
        self.assertNotIn('gp_preorder_date', row)

    def test_play_only_requires_local_selection_and_never_invents_dates(self):
        feed = {'games': []}
        def get(url):
            if url == play.COLLECTION:
                return ('<a href="/store/apps/details?id=tw.game.studio">新遊戲</a>'
                        '<a href="/store/apps/details?id=tw.game.other">小眾遊戲</a>')
            if url == play.store_link('tw.game.studio'):
                return self.play_html('tw.game.studio', title='新遊戲')
            if url == play.store_link('tw.game.other'):
                return self.play_html('tw.game.other', publisher='Unknown', title='小眾遊戲')
            return ''
        pairs, records = play.collect([], [], {}, date(2026, 12, 31), get)
        merge_play(feed, self.intel['publisher_watch'], pairs, records)
        self.assertEqual([g['game'] for g in feed['games']], ['新遊戲'])
        row = feed['games'][0]
        self.assertTrue(row['focus'])
        self.assertEqual(row['gp_first_seen'], '2026-12-31')
        for field in ('ios_url', 'gp_expected_date', 'registration_date', 'gp_preorder_date'):
            self.assertNotIn(field, row)

    def test_play_refresh_failure_and_release(self):
        package = 'tw.studio.game'
        older = dict(play.parse_detail(package, self.play_html(package)), app_id='1',
                     gp_checked='2026-12-31', gp_first_seen='2026-12-28')
        feed = self.run_build(self.details)
        def recheck(day, page=''):
            pairs, data = play.collect(feed['games'], [older], {}, date.fromisoformat(day),
                                       lambda url: page if url == play.store_link(package) else '')
            self.assertEqual(pairs['1'], package)
            return data[package]
        delayed = recheck('2027-01-01')
        self.assertEqual(delayed['gp_checked'], '2026-12-31')
        self.assertTrue(delayed['gp_recheck'])
        self.assertEqual(recheck('2027-01-02')['gp_status'], 'unknown')
        current = recheck('2027-01-01', self.play_html(package))
        self.assertEqual(current['gp_first_seen'], '2026-12-28')
        released = recheck('2027-01-01', self.play_html(package, flag=2, released=['2027年1月1日']))
        self.assertEqual(released['gp_status'], 'released')
        self.assertNotIn('gp_recheck', released)

    def test_play_snapshot_has_unique_packages_and_dated_evidence(self):
        rows = [g for g in read('calendar')['games'] if g.get('gp_id')]
        self.assertEqual(len({g['gp_id'] for g in rows}), len(rows))
        for g in rows:
            self.assertEqual(g['gp_url'], play.store_link(g['gp_id']))
            self.assertIn(g['gp_status'], {'preregister', 'released', 'unknown'})
            self.assertTrue(g.get('gp_checked'))
            if g['gp_status'] == 'preregister':
                self.assertLessEqual(g['gp_first_seen'], g['gp_checked'])
                self.assertIn('tw', g['regions'])


if __name__ == '__main__':
    unittest.main()
