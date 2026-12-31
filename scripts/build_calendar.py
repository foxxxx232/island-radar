"""Build the public release feed. Qimai records come from dated browser reviews.
Never use account/session information. Recheck known IDs via Apple's public lookup.
"""
import datetime as dt
import json
import pathlib
import re
import urllib.request
from focus import key
import play_preorders as play
from opencc import OpenCC

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'data'
simplify = OpenCC("t2s").convert
TAIPEI = dt.timezone(dt.timedelta(hours=8))
# Editorial decisions use App IDs so a rename cannot undo a review. New
# preorders need a watchlist match or market evidence before publication.
EXCLUDED_IDS = {'6839877759', '6813079661'}  # Bakso Life, Soccer Kickoff League
PICKS = {
    **{ident: reason for ident, (_, reason) in play.NEW_PAIRS.items()},
    '6804958931': 'RO 系列 · 台港澳事前預約',
    '6759413398': 'Kakao Games · 奧丁系列 MMORPG',
    '6805117419': 'LINE Games · 創世紀戰系列',
    '6788333666': '神契之印 · 修仙 MMORPG 與多人對戰',
    '6780335064': '無限大 · 都市開放世界 RPG',
    '6783646308': '魔卡紀元 · 繁中策略卡牌 RPG',
    '6746180100': 'KONAMI · 幻想水滸傳系列',
    '6759781273': 'Smilegate · 死亡帳號改編作品',
    '6745814650': 'COGNOSPHERE · 崩壞系列',
    '6749342133': '三麗鷗自家發行的角色音樂遊戲',
    '6786529686': '少年歌行 · 授權武俠卡牌 RPG',
    '6779527511': 'Neptune · 繁中動作 RPG 風之痕跡',
    '6449565026': 'TEAM42 · 繁中多人線上養成 RPG',
    '6762336894': 'NADDIC GAMES · 中年騎士系列',
    '6740911222': 'Beeworks · 菇菇系列',
}
# Observed in the TW iPhone + iPad games chart. Not live ranks or launch evidence.
RANKS = {'6741567125': (10, 'Clash of Critters'), '6742404452': (35, 'Monster Must Die'),
         '6789467258': (94, 'Survivor: Ace')}
APP_MAGIC = 'https://appmagic.rocks/top-charts/apps?aggregation=day&date=2026-12-29&country=TW&tag=3&store=4'


def read(name):
    return json.loads((ROOT / (name + '.json')).read_text(encoding='utf-8'))


def lookup(ids):
    result = {}
    for start in range(0, len(ids), 35):
        path = 'https://itunes.apple.com/lookup?id=' + ','.join(ids[start:start+35]) + '&country=tw'
        try:
            req = urllib.request.Request(path, headers={'User-Agent': 'IslandRadar/1.0'})
            with urllib.request.urlopen(req, timeout=20) as response:
                apps = json.load(response)['results']
            for app in apps:
                ident = str(app.get('trackId'))
                if ident in ids and '6014' in map(str, app.get('genreIds', [])):
                    result[ident] = app
        except (OSError, ValueError, KeyError) as exc:
            print('Apple TW lookup failed, keeping last checked values:', exc)
    return result


def ios_id(g):
    found = re.search(r'/id(\d+)', g.get('ios_url') or '')
    return found[1] if found else ''


def store_url(ident):
    return 'https://apps.apple.com/tw/app/id' + ident


def enrich(g, a, checked):
    release = str(a.get('releaseDate') or '')[:10]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', release):
        return
    g.update(apple_date=release, apple_checked=checked, seller=a.get('sellerName'),
             screenshots=(a.get('screenshotUrls') or a.get('ipadScreenshotUrls') or [])[:5])
    genres = [x for x in a.get('genres', []) if x != '遊戲']
    if g.get('genre') not in (None,'','遊戲','Games','待確認') and not g.get('qimai_date'):
        genres = list(dict.fromkeys(g['genre'].split(' / ') + genres))
    g['genre'] = ' / '.join(genres) or '遊戲'
    g['store_excerpt'] = (a.get('description') or '').strip()[:210]


def watched(game, watches):
    identities = {key(game.get(k)) for k in ('publisher','seller')} - {''}
    matches = []
    for w in watches:
        products = {key(p) for name in w.get('products', []) for p in name.split(' / ')}
        accounts = {key(e['name'].split('（')[0]) for e in w['entities'] if '待核實' not in e['name']}
        if key(game['game']) in products or identities & accounts:
            matches.append(w['brand'])
    return matches


def selection_reason(game, reviewed):
    ident = game.get('app_id')
    if ident in EXCLUDED_IDS:
        return None
    if game['focus']:
        return '重點廠商觀察名單'
    if ident in PICKS:
        return '編輯精選 · ' + PICKS[ident]
    if reviewed:
        return '台灣市場預約或上市報導'
    if game.get('tw_grossing'):
        hit = game['tw_grossing']
        return f"台灣 iOS 遊戲暢銷榜第 {hit['rank']} 名（{hit['date']}）"
    return None


def search_terms(g):
    tokens = [g['game'], g.get('publisher'), g.get('genre'), *g['brands'], *g.get('aliases', []),
              g.get('gp_title'), g.get('gp_publisher')]
    g['simplified'] = ' '.join(text for t in tokens if t and (text := simplify(t)) != t)


def merge_play(feed, watches, pairs, details):
    games = feed['games']
    used = set()
    for g in games:
        package = pairs.get(g.get('app_id'))
        if package not in details or package in used:
            continue
        record = details[package]
        g.update({k: v for k, v in record.items() if k.startswith('gp_')})
        used.add(package)
        search_terms(g)

    # The Taiwan collection is discovery, not a reason to list every game.
    # Include only reviewed titles and the monitored publishers' own accounts.
    for package, p in details.items():
        if package in used or p['gp_status'] != 'preregister':
            continue
        if any(key(p['gp_title']) == key(g['game']) for g in games):
            continue  # Ambiguous names require review before joining.
        pick = play.PLAY_PICKS.get(package)
        g = dict(p, game=p['gp_title'], publisher=p['gp_publisher'], regions=['tw'],
                 status='Google Play 預訂', source='Google Play 台灣商店', url=p['gp_url'])
        brands = watched(g, watches)
        if p.get('gp_developer_id'):
            account = 'https://play.google.com/store/apps/dev?id=' + p['gp_developer_id']
            for watch in watches:
                if any(e.get('url', '').split('&')[0] == account and '待核實' not in e['name']
                       for e in watch['entities']) and watch['brand'] not in brands:
                    brands.append(watch['brand'])
        if not (pick or brands):
            continue
        g.update(brands=brands, focus=bool(brands), pick=bool(pick),
                 selection_reason='重點廠商觀察名單' if brands else '編輯精選 · ' + pick)
        search_terms(g)
        games.append(g)
    feed['gp_collection_url'] = play.COLLECTION


def build(intel, chart, snapshot, previous, today, details):
    games, ids, names = [], {}, {}
    old = {x['app_id']:x for x in previous.get('games', []) if x.get('app_id')}
    def entry(game, ident):
        # A tracked media lead can be enriched by store identity, but titles
        # cannot combine two distinct App Store IDs.
        other = ids.get(ident) or names.get(key(game['game']))
        if other and (not ident or not other.get('app_id') or ident == other['app_id']):
            game = other
        else:
            games.append(game)
        if ident:
            game['app_id'] = ident
            ids[ident] = game
        names[key(game['game'])] = game
        return game

    for original in intel['preorders']:
        if original.get('regions') and not set(original['regions']) & {'tw','hk','mo'}:
            continue
        record = entry(original.copy(), ios_id(original))
        # Only accept a reviewed regional report. A media lead gaining a Taiwan
        # store link during the join below is not evidence of a local campaign.
        if ('tw' in (original.get('regions') or []) and original.get('url')
                and re.search(r'巴哈|GNN|4Gamers|遊戲基地|MyCard', original.get('source') or '', re.I)
                and '待複核' not in (original.get('status') or '')):
            record['_tw_report'] = True

    for row in snapshot['items']:
        ident = row['id']
        date = dt.date.fromisoformat(row['date']).isoformat()
        g = entry(dict(game=row['game'], publisher=row['publisher'], genre='遊戲',
                       url=snapshot['url'], source='七麥數據', regions=['tw']), ident)
        g.update(qimai_date=date, qimai_url=f'https://www.qimai.cn/app/appstatus/appid/{ident}/country/tw',
                 ios_url=store_url(ident), icon=row['icon'])
        g['regions'] = sorted(set(g.get('regions', [])) | {'tw'})
        if g.get('publisher') in (None, '', '待核實'):
            g['publisher'] = row['publisher']
        for field in ('apple_date','apple_checked','seller','screenshots','genre','store_excerpt'):
            if field in old.get(ident, {}):
                g[field] = old[ident][field]
        if ident in details:
            enrich(g, details[ident], today.isoformat())
        actual = g.get('apple_date')
        if not g.get('launch_date') and not g.get('ios_release_date'):
            if actual and actual <= today.isoformat() and g['apple_checked'] >= actual:
                g['ios_release_date'] = actual
                g['status'] = 'iOS 商店已上架'
            else:
                g['ios_expected_date'] = actual or date
                g['status'] = 'iOS 預訂 · 預計上架'
        if g.get('expected_date') == date:
            g.pop('expected_date')

    # A Play discovery can have an iOS counterpart missing from the Qimai review.
    # Use its own Apple record and never assign that date to Android.
    for ident, (name, _) in play.NEW_PAIRS.items():
        app = details.get(ident, {})
        prior = old.get(ident, {})
        if ident in ids or not (app or prior.get('apple_checked')):
            continue
        title = app.get('trackName') or next(iter(prior.get('aliases', [])), name)
        entry(dict(game=name, publisher=app.get('artistName') or prior.get('publisher'),
                   aliases=[title] if title != name else [], regions=['tw'], source='Apple 台灣商店',
                   url=store_url(ident), ios_url=store_url(ident), status='iOS 預訂'), ident)

    for ident, g in ids.items():
        if g.get('qimai_date') or g.get('launch_date') or g.get('ios_release_date'):
            continue
        prior = old.get(ident, {})
        if ident in details:
            a = details[ident]
            enrich(g, a, today.isoformat())
            g['icon'] = a.get('artworkUrl100') or g.get('icon')
        elif prior.get('apple_checked'):
            for field in ('apple_date','apple_checked','seller','screenshots','genre','store_excerpt','icon'):
                g[field] = prior.get(field)
        if g.get('apple_date'):
            if g['apple_date'] <= g['apple_checked']:
                g['ios_release_date'] = g['apple_date']
            else:
                g['ios_expected_date'] = g['apple_date']

    cutoff = (today - dt.timedelta(days=90)).isoformat()
    # Keep recently seen releases even after they leave the top 100.
    for ident, prior in old.items():
        if prior.get('chart_release') and ident not in ids and prior['ios_release_date'] >= cutoff:
            entry(prior.copy(), ident)
    tw = chart['countries']['tw']
    for app in tw.get('free', []) + tw.get('grossing', []):
        ident = str(app['id'])
        date = (app.get('release_date') or '')[:10]
        if not date or date > today.isoformat():
            continue
        if ident not in ids and date < cutoff and ident not in RANKS:
            continue
        g = entry(dict(game=app['title'],publisher=app['publisher'],regions=['tw'],chart_release=True,
                       source='Apple 台灣商店',url=store_url(ident),status='iOS 商店已上架'),ident)
        g.update(ios_release_date=date, seller=app.get('seller'), ios_url=store_url(ident))
        g['regions'] = sorted(set(g.get('regions', [])) | {'tw'})
        if g.get('publisher') in (None, '', '待核實'):
            g['publisher'] = app['publisher']
        if not g.get('icon'):
            g['icon'] = app.get('icon')
        if not g.get('screenshots'):
            g['screenshots'] = (app.get('screenshots') or [])[:5]
        if g.get('chart_release'):
            g['genre'] = ' / '.join(x for x in app.get('genres', []) if x != '遊戲') or '遊戲'
            g['store_excerpt'] = (app.get('description') or '').strip()[:210]

    ranks = {str(x['id']): x['rank'] for x in tw.get('grossing', [])
             if isinstance(x.get('rank'), int) and 1 <= x['rank'] <= 100}
    if ranks:
        chart_date = dt.datetime.fromisoformat(chart['fetched_at']).astimezone(TAIPEI).date().isoformat()
    selected = []
    for g in games:
        ident = g.get('app_id')
        if ident in ranks:
            g['tw_grossing'] = dict(rank=ranks[ident], date=chart_date)
        elif old.get(ident, {}).get('tw_grossing'):
            g['tw_grossing'] = old[ident]['tw_grossing']
        if g.get('tw_grossing', {}).get('date', '') < cutoff:
            g.pop('tw_grossing', None)
        if g.get('ios_release_date') and not g.get('launch_date'):
            g['status'] = 'iOS 商店已上架'
        if g.get('apple_date') and g.get('expected_month') == g['apple_date'][:7]:
            g.pop('expected_month')
        if ident in RANKS:
            rank, name = RANKS[ident]
            g['appmagic'] = dict(rank=rank, title=name, date='2026-12-29', url=APP_MAGIC)
        g['brands'] = watched(g, intel['publisher_watch'])
        g['focus'] = bool(g['brands'] or g.get('auto_ios') or
                          (g.get('focus') and not g.get('chart_release')))
        g['pick'] = ident in PICKS
        reason = selection_reason(g, g.pop('_tw_report', False))
        if not reason:
            continue
        g['selection_reason'] = reason
        selected.append(g)
        search_terms(g)
        if g.get('ios_release_date') or g.get('launch_date'):
            for field in ('estimated_window','ios_expected_date','expected_date','expected_month'):
                g.pop(field, None)
    return dict(games=selected, qimai_observed=snapshot['observed_on'], qimai_url=snapshot['url'],
                qimai_count=sum(1 for g in selected if g.get('qimai_date')), sync_date=today.isoformat())


def main():
    snapshot = read('qimai-tw')
    ids = [r['id'] for r in snapshot['items']]
    if not ids or len(set(ids)) != len(ids) or not all(re.fullmatch('[0-9]+',i) for i in ids):
        raise ValueError('Incomplete or duplicated Qimai App IDs')
    path = ROOT / 'calendar.json'
    prev = read('calendar') if path.exists() else {}
    today = dt.datetime.now(TAIPEI).date()
    intel = read('intelligence')
    ids.extend(ios_id(g) for g in intel['preorders'] if ios_id(g) and 'tw' in g.get('regions', [])
               and not (g.get('launch_date') or g.get('ios_release_date')))
    ids.extend(play.NEW_PAIRS)
    apple = lookup(list(dict.fromkeys(ids)))
    result = build(intel, read('appstore'), snapshot, prev, today, apple)
    pairs, details = play.collect(result['games'], prev.get('games', []), apple, today)
    merge_play(result, intel['publisher_watch'], pairs, details)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(len(result['games']), 'calendar games')


if __name__ == '__main__':
    main()
