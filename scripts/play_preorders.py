"""Taiwan Play preregistration, independent of chart rank and iOS scheduling."""
import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from bs4 import BeautifulSoup
from focus import key

PLAY = 'https://play.google.com/store/'
LOCALE = 'hl=zh_TW&gl=TW'
COLLECTION = PLAY + 'apps/collection/promotion_3000000d51_pre_registration_games?' + LOCALE
PACKAGE = re.compile(r'[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+')

# Stable cross-store identities reviewed on the Taiwan storefronts. These are
# NOT assertions that preregistration is active. Re-read each store's state.
PAIRS = {
    '6841493968': 'com.xttctw.gp',
    '6804958931': 'com.ggv.rogohmt.aos',
    '6759413398': 'com.kakaogames.odinq',
    '6805117419': 'com.linegames.gmi',
    '6820426309': 'com.xsmx.tw.google',
    '6805020515': 'com.global.zx',
    '6788333666': 'com.codex.gp.shark',
    '6749342133': 'jp.co.sanrio.kawaiimelive',
    '6780335064': 'com.heartcore.ananta.tw',
    '6783646308': 'com.manaera.gggame',
    '6762336894': 'com.naddic.bongsik2',
    '6740911222': 'jp.co.beeworks.nameko.tei',
    '6779527511': 'com.neptune.windtrace',
    '6449565026': 'kr.team42.bi.client',
    '6746180100': 'jp.konami.suikoden.starleap',
    '6759781273': 'com.smilegate.deadaccount.stove.google',
    '6809360644': 'com.bandainamcoent.gundamblitzorder_ww',
    '6762597050': 'com.bbgame.taiko.gp.asia',
    '6776575982': 'com.com2usholdings.rose.android.google.global.normal',
    '6830086143': 'com.com2usholdings.monwarrotl.android.google.global.normal',
    '6830972481': 'com.mover.twultraman',
    '6820477628': 'com.mover.twd8',
}
# Selected from Play's Taiwan preregistration collection. Check Apple TW for
# the counterparts even when the Qimai snapshot does not contain their IDs.
NEW_PAIRS = {
    '6809360644': ('鋼彈激戰指令', 'Bandai Namco · 機動戰士鋼彈系列'),
    '6762597050': ('太閤立志傳 亂世立身錄', '太閤立志傳Ⅴ DX 授權策略遊戲'),
    '6776575982': ('ASVALD: THE UNSEEN', 'Com2uS Holdings · 繁中 MMORPG'),
    '6830086143': ('怪獸軍閥：傳奇重生', 'Com2uS Holdings · 怪獸軍閥系列'),
    '6830972481': ('超人力霸王：光之英雄', 'Mover Games · 超人力霸王授權卡牌 RPG'),
    '6820477628': ('失落神域：倖存者', 'Mover Games · 繁中冒險 RPG'),
}
PLAY_PICKS = {
    'com.dino.steeltw': 'BLANCOZONE · 台灣版末日生存策略遊戲',
    **{PAIRS[ident]: reason for ident, (_, reason) in NEW_PAIRS.items()},
}


def store_link(package):
    if not PACKAGE.fullmatch(package):
        raise ValueError('Invalid Google Play package')
    return PLAY + 'apps/details?id=' + package + '&' + LOCALE


def fetch(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'IslandRadar/1.0', 'Accept-Language': 'zh-TW'})
        with urllib.request.urlopen(req, timeout=12) as response:
            return response.read(4000000).decode('utf-8', 'replace')
    except (OSError, ValueError) as exc:
        print('Play TW unavailable:', url[:95], str(exc)[:60])
        return ''


def parse_detail(package, page):
    """Read the primary app only. ds:5 availability 1 is Play's preregister
    flag (google-play-scraper/lib/app.js). Missing fields, ads, missing ratings,
    store descriptions and a future Apple date cannot establish this status.
    """
    marker = re.search(r"AF_initDataCallback\(\{key:\s*'ds:5'[^}]{0,160}?data:\s*", page)
    if not marker:
        return None
    try:
        data = json.JSONDecoder().raw_decode(page, marker.end())[0][1][2]
        genre = data[79][0][0]
        if data[77][0] != package or not genre[2].startswith('GAME'):
            return None
        flag = data[18][0]
        if type(flag) is not int or flag not in (1, 2) or (flag == 1 and data[10]):
            return None
        developer = data[68]
        record = dict(gp_id=package, gp_title=data[0][0], gp_publisher=developer[0],
                      gp_url=store_link(package), gp_status='preregister' if flag == 1 else 'released',
                      genre=genre[0])
        if not record['gp_title'] or not record['gp_publisher']:
            return None
        dev = re.search(r'/dev\?id=(\d+)', str(developer[1]))
        if dev:
            record['gp_developer_id'] = dev[1]
        if data[95]:
            record['icon'] = data[95][0][3][2]
        if data[78]:
            record['screenshots'] = [s[3][2] for s in data[78][0][:5]]
        if data[72]:
            record['store_excerpt'] = html.unescape(re.sub('<[^>]*>', ' ', data[72][0][1])).strip()[:210]
        return record
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None


def packages(page, title=None):
    soup = BeautifulSoup(page, 'html.parser')
    found = set()
    for a in soup.select('a[href^="/store/apps/details?id="]'):
        package = urllib.parse.parse_qs(urllib.parse.urlsplit(a['href']).query).get('id', [''])[0]
        if not PACKAGE.fullmatch(package):
            continue
        if title and not any(key(t) == key(title) for t in a.stripped_strings):
            continue
        found.add(package)
    return found


def same_game(g, play, apple):
    """Require both a matching title and matching developer or app identity."""
    titles = {key(v) for v in [g['game'], *g.get('aliases', [])]}
    identities = {key(g.get(k)) for k in ('publisher', 'seller')} - {'', key('待核實')}
    return key(play['gp_title']) in titles and (
        key(play['gp_publisher']) in identities or apple.get('bundleId') == play['gp_id'])


def collect(games, previous, apple, today, get=fetch):
    # Also look up new selected iOS games not in the reviewed identity map.
    # Discovery via search/collection is a lead; detail status is mandatory.
    pairs = PAIRS.copy()
    old = {g['gp_id']: g for g in previous if g.get('gp_id')}
    for package, g in old.items():
        if g.get('app_id'):
            pairs.setdefault(g['app_id'], package)
    upcoming = [g for g in games if 'tw' in g.get('regions', []) and not
                (g.get('ios_release_date') or g.get('launch_date'))]
    pending = [g for g in upcoming if g.get('app_id') not in pairs]
    candidates = set(PLAY_PICKS) | {pairs[g['app_id']] for g in upcoming if g.get('app_id') in pairs}
    candidates.update(k for k, g in old.items() if g.get('gp_status') != 'released')
    with ThreadPoolExecutor(max_workers=4) as pool:
        listing = pool.submit(get, COLLECTION)
        searches = [PLAY + 'search?q=' + urllib.parse.quote(g['game']) + '&c=apps&' + LOCALE
                    for g in pending]
        for g, page in zip(pending, pool.map(get, searches)):
            candidates.update(packages(page, g['game']))
        candidates.update(packages(listing.result()))

        def check(package):
            return parse_detail(package, get(store_link(package)))

        details = {}
        for package, record in zip(sorted(candidates), pool.map(check, sorted(candidates))):
            prior = old.get(package, {})
            if record:
                record['gp_checked'] = today.isoformat()
                if record['gp_status'] == 'preregister':
                    record['gp_first_seen'] = prior.get('gp_first_seen') or today.isoformat()
                details[package] = record
            elif prior.get('gp_checked'):
                # Keep the last observation dated. A missed check must never
                # create a new registration or report a release.
                cached = {k: v for k, v in prior.items() if k.startswith('gp_') or
                          k in ('icon', 'screenshots', 'store_excerpt', 'genre')}
                cached['gp_recheck'] = True
                if cached['gp_checked'] < (today - dt.timedelta(days=1)).isoformat():
                    cached['gp_status'] = 'unknown'
                details[package] = cached

    for g in pending:
        ident = g.get('app_id')
        matches = [pkg for pkg, p in details.items() if pkg not in pairs.values()
                   and same_game(g, p, apple.get(ident, {}))]
        if ident and len(matches) == 1:
            pairs[ident] = matches[0]
    print('Google Play TW:', len(details), 'listings,',
          sum(bool(p.get('gp_recheck')) for p in details.values()), 'pending recheck')
    return pairs, details
