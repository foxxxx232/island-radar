"""Build the public release feed. Qimai records come from dated browser reviews.
Never use account/session information. Recheck known IDs via Apple's public lookup.
"""
import datetime as dt
import json
import pathlib
import re
import urllib.request
from focus import key
from opencc import OpenCC

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'data'
simplify = OpenCC("t2s").convert
TAIPEI = dt.timezone(dt.timedelta(hours=8))
# Editorial picks are independent of the publisher watchlist.
PICKS = {'神契之印-血冠', '晶靈大暴走', '無限大', '浮世劍客：少年無雙', '創世紀戰：放置RPG',
         '魔卡紀元', '死亡帳號：蒼藍雙炎', '崩壞：因緣精靈', '幻想水滸傳 STAR LEAP Fantasy RPG',
         '奧丁 Q：女武神的呼喚', 'RO 仙境傳說：放置冒險記'}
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
        entry(original.copy(), ios_id(original))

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

    for g in games:
        ident = g.get('app_id')
        if g.get('ios_release_date') and not g.get('launch_date'):
            g['status'] = 'iOS 商店已上架'
        if g.get('apple_date') and g.get('expected_month') == g['apple_date'][:7]:
            g.pop('expected_month')
        if ident in RANKS:
            rank, name = RANKS[ident]
            g['appmagic'] = dict(rank=rank, title=name, date='2026-12-29', url=APP_MAGIC)
        g['brands'] = watched(g, intel['publisher_watch'])
        g['focus'] = bool(g['brands'] or g.get('focus'))
        g['pick'] = g['game'] in PICKS
        tokens = [g['game'],g.get('publisher'),g.get('genre'),*g['brands'],*g.get('aliases', [])]
        g['simplified'] = ' '.join(text for t in tokens if t and (text := simplify(t)) != t)
        if g.get('ios_release_date') or g.get('launch_date'):
            for field in ('estimated_window','ios_expected_date','expected_date','expected_month'):
                g.pop(field, None)
    return dict(games=games, qimai_observed=snapshot['observed_on'], qimai_url=snapshot['url'],
                qimai_count=len(snapshot['items']), sync_date=today.isoformat())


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
    result = build(intel,read('appstore'),snapshot,prev,today,lookup(list(dict.fromkeys(ids))))
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(len(result['games']), 'calendar games')


if __name__ == '__main__':
    main()
