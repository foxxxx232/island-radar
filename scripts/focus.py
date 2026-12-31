"""Match monitored products and store accounts without inferring ownership."""
import re
import unicodedata
from datetime import date


def key(value):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', value or '').casefold())


def update_focus(data, today, upcoming=()):
    titles, accounts = set(), set()
    for watch in data['publisher_watch']:
        for product in watch.get('products', []):
            titles.update(key(t) for t in product.split(' / ') if key(t))
        for entity in watch['entities']:
            name = entity['name'].split('（')[0]
            if name and '待核實' not in entity['name']:
                accounts.add(key(name))
    games = data['preorders']
    seen = set()
    for game in games:
        publisher = key(game.get('publisher'))
        if key(game['game']) in titles or publisher in accounts or game.get('auto_ios'):
            game['focus'] = True
        else:
            game.pop('focus', None)
        if game.get('ios_url'):
            seen.update(re.findall(r'/id(\d+)', game['ios_url']))
    existing = {key(g['game']): g for g in games}
    for developer, app in upcoming:
        if str(app.get('artistId')) != developer or '6014' not in map(str, app.get('genreIds', [])):
            continue
        try:
            expected = date.fromisoformat(app['releaseDate'][:10])
        except (KeyError, ValueError, TypeError):
            continue
        title = app.get('trackName')
        ident = str(app.get('trackId'))
        if expected <= today or not title or not ident.isdigit() or ident in seen:
            continue
        if key(title) in existing:
            continue
        url = 'https://apps.apple.com/tw/app/id' + ident
        game = dict(game=title, publisher=app.get('artistName') or app.get('sellerName'),
                    developer_id=developer, auto_ios=True, focus=True, regions=['tw'], status='iOS 預計上架（預訂待確認）',
                    ios_expected_date=expected.isoformat(), ios_url=url, url=url,
                    source='Apple 台灣商店', genre=app.get('primaryGenreName'),
                    icon=app.get('artworkUrl100'), screenshots=app.get('screenshotUrls', [])[:5])
        games.append(game)
        existing[key(title)] = game
        seen.add(ident)
