#!/usr/bin/env python3
"""Aggregate Taiwan mobile game news from multiple media search feeds; preserve curated evidence."""
from focus import update_focus, key as game_key
import json, pathlib, urllib.request, urllib.parse, xml.etree.ElementTree as ET, datetime, email.utils, re, difflib, time
PATH=pathlib.Path("data/intelligence.json")
data=json.loads(PATH.read_text(encoding="utf-8"))
now=datetime.datetime.now(datetime.timezone.utc)
queries=[
("台灣手遊新遊戲",'"手遊" "上市" when:14d'),
("港台預約",'("手遊" OR "手機遊戲") ("事前預約" OR "預先註冊" OR "預訂") when:45d'),
("巴哈預約",'site:gnn.gamer.com.tw ("事前預約" OR "事前登錄" OR "預訂" OR "預約開跑") when:60d'),
("巴哈上線",'site:gnn.gamer.com.tw ("正式上市" OR "正式上線" OR "開服") 手遊 when:45d'),
("FB預約",'site:facebook.com ("事前預約" OR "事前登錄" OR "預約開啟") ("手遊" OR "遊戲") when:45d'),
("FB預訂",'site:facebook.com ("商店預訂" OR "預先註冊" OR "雙平台預約") when:45d'),
("遊戲基地預約",'site:news.gamebase.com.tw ("預約開啟" OR "事前預約") when:45d'),
("4Gamers預約",'site:4gamers.com.tw ("事前預約" OR "預先註冊") when:45d'),
("遊戲行銷",'"手遊" "代言" OR "聯名" OR "KOL" when:30d'),
("4Gamers",'site:4gamers.com.tw/news/detail 手遊 when:14d'),
("遊戲基地",'site:news.gamebase.com.tw/news/detail 手遊 when:14d'),
("巴哈姆特",'site:gnn.gamer.com.tw 手機遊戲 when:14d'),
("GameApps 香港",'site:gameapps.hk 手遊 預約 when:30d'),
]
# Publisher-aware discovery: brand names and observed store-account identities.
# Search results remain unverified leads until a game-specific store or official source confirms status.
for watch in data.get("publisher_watch", []):
    brand=watch.get("brand","").split(" ")[0]
    if not brand:continue
    queries.append(("發行商追蹤："+brand, '"'+brand+'" ("事前預約" OR "預訂" OR "開放預約" OR "新遊戲" OR "正式上線") when:60d'))
# Query high-signal publisher aliases separately to catch changes in store account names.
for alias in ["SPGame", "Sky Entertainment Network", "JOYSTAR GAME", "Joy Nice Games", "Kingnet Technology", "IYAGAMES", "BILIBILI HK", "FARLIGHT", "GORILLA ENTERTAINMENT", "HABBY PTE. LTD.", "LTGAMES GLOBAL", "Nuverse Games"]:
    queries.append(("商店主體："+alias, '"'+alias+'" ("遊戲" OR "pre-register" OR "預約") when:60d'))
def relevant(title):
    mobile=re.search(r"手遊|手機遊戲|行動遊戲|移動遊戲|事前預約|事前登錄|預先註冊|預註冊|App Store|Google Play|Android|iOS|MMORPG",title,re.I)
    game=re.search(r"《[^》]+》|遊戲|電玩|RPG|SLG|三國|寶可夢|Pokémon|Garena|NEXON|騰訊|網易|遊戲業",title,re.I)
    noise=re.search(r"滑鼠|鍵盤|顯示卡|筆電|主機維修|Steam原版|車色|汽車售價|房地產|桌機|機殼|處理器|顯示器",title,re.I)
    return bool((mobile or game) and not noise and (mobile or not re.search(r"Steam|PS5|Switch|PC版|主機",title,re.I)))
# Exclude Yam News (蕃新聞) and its syndicated links from all news sources.
def blocked_source(item):
    source=str(item.get("source",""))
    title=str(item.get("title",""))
    url=str(item.get("url",""))
    return bool(re.search(r"蕃新聞|番新聞|yam news|PChome(?: Online)?(?: 新聞)?",source+" "+title,re.I) or re.search(r"(?:n\\.yam\\.com|(?:^|\\.)pchome\\.com\\.tw)",url,re.I))

# Existing game coverage is only relevant for genuinely major new developments.
major_existing_update=re.compile(r"IP.{0,12}聯動|聯動|聯名|大型改版|重大更新|新資料片|全新賽季|重大改版|大型資料片|全新版本|重大合作|正式宣布代言",re.I)
# Confirmed old launches; extend this registry only after verifying launch dates.
released_games={"英雄刷刷刷":"2025-05-22"}
def outdated_game_story(title,published):
    if not any(game in title and str(published or "")[:10]>launch for game,launch in released_games.items()):return False
    return not bool(major_existing_update.search(title))
# Do not recycle old news into a current weekly digest, even when the source republishes it.
def stale_article(published,days=30):
    try:return (now.date()-datetime.date.fromisoformat(str(published)[:10])).days>days
    except Exception:return True
# Known released products must not be recycled as new preregistration headlines.
# Dates require official or contemporaneous launch evidence.
def obsolete_prereg(title,published):
    if not re.search(r"預約|預訂|事前登錄|事前預約|預先註冊|預註冊",title):return False
    return any(game in title and str(published or "")[:10]>launch for game,launch in released_games.items())
articles={x["url"]:x for x in data.get("news",[]) if x.get("url") and relevant(x.get("title","")) and not obsolete_prereg(x.get("title",""),x.get("published_at","")) and not outdated_game_story(x.get("title",""),x.get("published_at","")) and not blocked_source(x) and not stale_article(x.get("published_at",""))}
marketing_terms=re.compile(r"代言|KOL|網紅|實況|聯名|聯動|合作|主題曲|演唱會|戶外|快閃|地鐵|捷運|廣告|宣傳",re.I)
pre_terms=re.compile(r"事前預約|事前登錄|預先註冊|預註冊|開放預約|預約開啟|預約開跑|商店預訂|預訂開啟|雙平台預約|搶先預約")
for label,query in queries:
    url="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":query,"hl":"zh-TW","gl":"TW","ceid":"TW:zh-Hant"})
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 IslandRadar/1.0"})
        with urllib.request.urlopen(req,timeout=17) as response:
            root=ET.fromstring(response.read(2000000))
        count=0
        for node in root.findall(".//item")[:45]:
            title=(node.findtext("title") or "").strip()
            link=(node.findtext("link") or "").strip()
            published=(node.findtext("pubDate") or "").strip()
            source_node=node.find("source")
            source=(source_node.text or label).strip() if source_node is not None else label
            if not title or not link.startswith("https://") or not relevant(title):continue
            try:
                stamp=email.utils.parsedate_to_datetime(published)
                if (now-stamp.astimezone(datetime.timezone.utc)).days>35:continue
                pub=stamp.date().isoformat()
            except Exception:pub=published
            tags=[]
            if marketing_terms.search(title):tags.append("行銷動態")
            if pre_terms.search(title):tags.append("事前預約")
            if re.search(r"上市|公測|上線",title):tags.append("上線")
            if blocked_source({"source":source,"title":title,"url":link}) or obsolete_prereg(title,pub) or outdated_game_story(title,pub):continue
            articles.setdefault(link,{"title":title,"url":link,"source":source,"published_at":pub,"tags":tags,"source_type":"media_report"})
            count+=1
        print("News",label,count)
    except Exception as e:
        print("News feed unavailable",label,str(e)[:140])
def key(x):return str(x.get("published_at",""))[:10]
data["news"]=sorted(articles.values(),key=key,reverse=True)[:160]
# Weekly Taiwan entertainment and public-interest trends from published news.
# These are headlines from media sources, not unverified forum allegations.
topic_queries=[
 ("明星話題",'(藝人 OR 明星 OR 演員 OR 歌手) (離婚 OR 婚變 OR 爭議 OR 事件 OR 政治) when:7d'),
 ("娛樂焦點",'(金馬獎 OR 金曲獎 OR 金鐘獎 OR 演唱會 OR 影視) (得獎 OR 入圍 OR 焦點 OR 公布) when:7d'),
 ("社會熱議",'台灣 (重大事件 OR 社會熱議 OR 熱門時事 OR 焦點新聞) when:7d')
]
# Celebrity whitelist: major Taiwan/HK entertainers and identifiable prior game endorsers.
major_stars=["周杰倫","蔡依林","林志玲","劉德華","郭富城","張學友","黎明","周星馳","成龍","王力宏","蕭敬騰","林俊傑","五月天","阿信","舒淇","賈靜雯","林心如","楊冪","迪麗熱巴","趙露思","肖戰","王一博","李多慧","大S","小S","徐熙媛","徐熙娣","張惠妹","田馥甄","吳宗憲","羅志祥","柯震東","彭于晏","安心亞","曾莞婷","郭書瑤"]
# Add previously tracked game endorsers when the person is named explicitly.
for c in data.get("campaigns",[]):
    if "代言" not in str(c.get("type","")):continue
    detail=str(c.get("detail",""))
    for name in re.findall(r"([\u4e00-\u9fff]{2,4})(?:擔任|出任|正式|受邀|為.{0,8})?代言",detail):
        if name not in ("遊戲","品牌","正式","邀請","合作"):major_stars.append(name)
major_stars=list(dict.fromkeys(major_stars))
def event_key(title,category):
    t=re.sub(r"\s*[-–｜|]\s*[^-–｜|]{2,24}$","",title)
    # One main story per award ceremony / announcement stage, not dozens of listicles.
    if category=="娛樂焦點":
        for award in ("金馬獎","金鐘獎","金曲獎"):
            if award in t:
                stage="得獎" if re.search(r"得獎|獲獎|奪獎|封后|封王|得主|揭曉",t) else "入圍" if "入圍" in t else "典禮"
                return award+stage
    t=re.sub(r"【[^】]*】|《[^》]*》|[0-9０-９]+|[^\u4e00-\u9fffA-Za-z]","",t)
    return t[:22]
topic_items=[]
for topic,query in topic_queries:
    feed="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":query,"hl":"zh-TW","gl":"TW","ceid":"TW:zh-Hant"})
    try:
        req=urllib.request.Request(feed,headers={"User-Agent":"Mozilla/5.0 IslandRadar/1.0"})
        with urllib.request.urlopen(req,timeout=15) as response:root=ET.fromstring(response.read(1200000))
        for node in root.findall(".//item")[:30]:
            title=(node.findtext("title") or "").strip()
            link=(node.findtext("link") or "").strip()
            pub=node.findtext("pubDate") or ""
            src=node.find("source");source=(src.text or "媒體") if src is not None else "媒體"
            if not title or not link.startswith("https://"):continue
            if blocked_source({"source":source,"title":title,"url":link}):continue
            if re.search(r"懶人包|命理|星座|運勢|算命|購物|折扣|促銷|網友爆料|未經證實|預測|獲獎率|評分TOP|直播哪裡看|出席一覽|完整名單|轉播平台",title,re.I):continue
            if topic=="明星話題" and not any(name in title for name in major_stars):continue
            if topic=="娛樂焦點" and not re.search(r"金馬獎|金鐘獎|金曲獎|奪獎|獲獎|得獎|入圍|頒獎|破紀錄|重大票房",title):continue
            try:
                dt=email.utils.parsedate_to_datetime(pub).astimezone(datetime.timezone.utc)
                if (now-dt).days>8:continue
                date=dt.date().isoformat()
            except Exception:continue
            topic_items.append({"title":title,"url":link,"source":source,"published_at":date,"category":topic,"importance":"medium","source_type":"media_report"})
    except Exception as e:print("Topical news feed unavailable",topic,str(e)[:120])
# Cluster repeated coverage. Heat means independent media coverage count, not social engagement.
clusters=[]
for n in sorted(topic_items,key=lambda x:x["published_at"],reverse=True):
    k=event_key(n["title"],n["category"]);match=None
    for group in clusters:
        if group["category"]!=n["category"]:continue
        if group["key"]==k or (k and difflib.SequenceMatcher(None,k,group["key"]).ratio()>=0.77):
            match=group;break
    if match is None:
        match={"key":k,"category":n["category"],"items":[]};clusters.append(match)
    match["items"].append(n)
result=[]
for group in clusters:
    items=group["items"];sources=len(set(x["source"] for x in items))
    best=next((x for x in items if re.search(r"得獎|獲獎|奪獎|公布|揭曉|證實|宣布",x["title"])),items[0]).copy()
    best["coverage_count"]=len(items);best["source_count"]=sources
    if sources>=3:
        best["heat_label"]="媒體高度關注"
        best["heat_basis"]="近 7 日同主題 "+str(sources)+" 個不同媒體來源"
    result.append(best)
data["topical_news"]=sorted(result,key=lambda n:n["published_at"],reverse=True)[:55]
# Meme watch: discover candidate trends from editorial sources without auto-publishing
# unverified view counts. Preserve curated entries across scheduled syncs.
meme_queries=[
 ("迷因趨勢",'台灣 (爆紅迷因 OR 洗腦神曲 OR 網路梗 OR 翻跳挑戰) when:14d'),
 ("迷因影音",'site:4gamers.com.tw (迷因 OR 爆紅神曲) when:14d'),
 ("社群話題",'site:dailyview.tw (迷因 OR 爆紅) when:21d')
]
meme_candidates={}
for label,query in meme_queries:
    feed="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":query,"hl":"zh-TW","gl":"TW","ceid":"TW:zh-Hant"})
    try:
        req=urllib.request.Request(feed,headers={"User-Agent":"Mozilla/5.0 IslandRadar/1.0"})
        with urllib.request.urlopen(req,timeout=12) as response:root=ET.fromstring(response.read(1000000))
        for node in root.findall(".//item")[:20]:
            title=(node.findtext("title") or "").strip()
            link=(node.findtext("link") or "").strip()
            if not title or not link.startswith("https://"):continue
            if not re.search(r"迷因|爆紅|神曲|網路梗|翻跳|百萬觀看|千萬觀看",title):continue
            if re.search(r"舊梗|回顧|懶人包|年度整理|2025年|2024年",title):continue
            try:
                date=email.utils.parsedate_to_datetime(node.findtext("pubDate") or "").date().isoformat()
            except Exception:continue
            source_node=node.find("source")
            source=(source_node.text or label) if source_node is not None else label
            meme_candidates.setdefault(link,{"title":title,"url":link,"source":source,"published_at":date,"review_status":"待人工確認熱度與原始影音"})
    except Exception as e:print("Meme discovery unavailable",label,str(e)[:120])
data["meme_candidates"]=sorted(meme_candidates.values(),key=lambda x:x["published_at"],reverse=True)[:40]
# Candidate preregistrations from media headlines, distinctly separated from confirmed official dates.
known_names={game_key(alias) for g in data["preorders"] if g.get("status")!="媒體預約線索（待複核）"
             for alias in [g["game"],*g.get("aliases",[])]}
candidates=[]
for article in data["news"]:
    if not pre_terms.search(article.get("title","")):continue
    if re.search(r"改版|週年|周年|活動|更新|伺服器|測試|復刻|DLC|擴充|新版本",article.get("title","")) and not re.search(r"新作|新遊戲|新手遊|上市",article.get("title","")):continue
    if re.search(r"突破|達成|破\d+萬|破十萬|破百萬",article.get("title","")) and not re.search(r"開放|開始|啟動",article.get("title","")):continue
    m=re.search(r"《([^》]{2,45})》",article["title"])
    if not m:continue
    game=m.group(1).strip()
    if game_key(game) in known_names:continue
    known_names.add(game_key(game))
    candidates.append({"game":game,"publisher":"待核實","status":"媒體預約線索（待複核）",
        "registration_date":None,"detected_at":article.get("published_at"),"expected_date":None,"estimate":"上市時間未公布",
        "evidence":"新聞標題提及預約，未確認官方預約頁或上市日期",
        "source":article["source"],"url":article["url"],"genre":"待確認","signals":["媒體預約線索"]})
data["preorders"]=[g for g in data.get("preorders",[]) if g.get("status")!="媒體預約線索（待複核）"]+candidates[:60]
# Optional low-confidence planning window: a rough 30–90 day period after
# announced preregistration, never treated as an official release date.
for g in data["preorders"]:
    if g.get("launch_date") or g.get("ios_release_date") or g.get("expected_month") or g.get("expected_date") or g.get("expected_precision") or not g.get("registration_date"):continue
    try:
        start=datetime.date.fromisoformat(g["registration_date"])
        if 0 <= (now.date()-start).days <= 90 and not g.get("rewards"):
            g["estimated_window"]=(start+datetime.timedelta(days=30)).isoformat()+" ～ "+(start+datetime.timedelta(days=90)).isoformat()
            g["estimated_method"]="僅依預約開啟日推算 30–90 天觀察窗，低信心、非官方預測"
    except ValueError:pass
# Resolve visual and metadata only for strict title matches in the public Apple store.
# A released iOS store listing is not evidence that a preregistration is still active.
def normal(t):return re.sub(r"[\W_]+","",str(t or "").casefold())
for g in data["preorders"][:25]:
    if g.get("launch_date") or g.get("ios_release_date") or g.get("ios_url"):continue
    if g.get("icon") and g.get("screenshots"):continue
    try:
        term=g.get("game","").strip()
        if len(term)<3:continue
        q=urllib.parse.urlencode({"term":term,"country":"tw","media":"software","entity":"software","limit":12})
        req=urllib.request.Request("https://itunes.apple.com/search?"+q,headers={"User-Agent":"IslandRadar/1.0"})
        with urllib.request.urlopen(req,timeout=8) as response:
            hits=json.loads(response.read(1500000)).get("results",[])
        matches=sorted(hits,key=lambda x:difflib.SequenceMatcher(None,normal(term),normal(x.get("trackName",""))).ratio(),reverse=True)
        if not matches:continue
        best=matches[0]
        score=difflib.SequenceMatcher(None,normal(term),normal(best.get("trackName",""))).ratio()
        if score<0.94:continue
        g["icon"]=best.get("artworkUrl512") or best.get("artworkUrl100") or ""
        g["screenshots"]=best.get("screenshotUrls",[])[:5]
        g["ios_url"]=best.get("trackViewUrl","")
        g["store_visual_source"]="Apple iTunes Search, exact-title verified"
        if g.get("publisher") in ("待核實",""):
            g["publisher"]=best.get("artistName","待核實")
        if g.get("genre") in ("待確認",""):
            g["genre"]=best.get("primaryGenreName","待確認")
        print("Preorder visual match:",term)
    except Exception as e:
        print("Preorder metadata lookup unavailable:",g.get("game"),str(e)[:100])

upcoming=[]
checked=set()
today=now.astimezone(datetime.timezone(datetime.timedelta(hours=8))).date()
# Audit known Apple developer IDs on each sync; preserve catalog evidence without
# mistaking an App Store listing or historical app for an active preorder.
for watch in data.get("publisher_watch", []):
    for ent in watch.get("entities", []):
        match=re.search(r"apps\.apple\.com/[^/]+/developer/(?:[^/]+/)?id(\d+)",ent.get("url",""))
        if not match:continue
        try:
            api="https://itunes.apple.com/lookup?"+urllib.parse.urlencode({"id":match.group(1),"entity":"software","country":"tw","limit":200})
            req=urllib.request.Request(api,headers={"User-Agent":"IslandRadar/1.0"})
            with urllib.request.urlopen(req,timeout=12) as response:
                result=json.loads(response.read(3000000))
            checked.add(match.group(1))
            upcoming.extend((match.group(1),x) for x in result.get("results",[]) if x.get("wrapperType")=="software")
            apps=[{"title":x.get("trackName"),"app_id":x.get("trackId"),"bundle_id":x.get("bundleId"),"seller":x.get("sellerName"),"url":x.get("trackViewUrl"),"release_date":str(x.get("releaseDate",""))[:10]} for x in result.get("results",[]) if x.get("wrapperType")=="software" and x.get("trackName")]
            if apps:
                ent["ios_catalog"]=apps[:120]
                ent["catalog_checked_at"]=now.date().isoformat()
                print("Apple publisher catalog",watch.get("brand"),len(apps))
        except Exception as e:
            print("Apple publisher catalog unavailable",watch.get("brand"),str(e)[:100])

# Marketing tracking is a rolling 3-month window. Preserve only verified, dated cases.
marketing_cutoff=(now.date()-datetime.timedelta(days=92)).isoformat()
data["campaigns"]=[c for c in data.get("campaigns",[]) if re.fullmatch(r"\d{4}-\d{2}-\d{2}",str(c.get("published_at",""))) and c["published_at"]>=marketing_cutoff and not blocked_source(c)]
for c in data["campaigns"]:
    if "marketing_cost_estimate" not in c:
        t=str(c.get("type",""))+" "+str(c.get("detail",""))
        level="高" if re.search(r"大巨蛋|101光雕|大型線下|演唱會|10位KOL|十大美女",t) else "中高" if re.search(r"代言|IP聯動|正版IP|聯動|KOL|線下|主題曲",t) else "中"
        c["marketing_cost_estimate"]={"level":level,"basis":"活動規模定性估計，非實際花費或報價","amount":None,"currency":"TWD","confidence":"低"}
    c.setdefault("media",{"image_url":None,"youtube_url":None,"facebook_url":None})
# Retain manually verified campaign records and only add new cases after source validation; publisher aliases are search leads, not proof of corporate ownership.
# Candidate headlines are not promoted to verified cases without source review.
data["marketing_news_candidates"]=[n for n in data.get("news",[]) if n.get("published_at","")>=marketing_cutoff and re.search(r"代言|品牌大使|聯動|聯名|IP合作|KOL|實況主|快閃|線下活動|演唱會|主題曲|廣告投放|大型改版",n.get("title","")) and not blocked_source(n)][:40]
# News is an evidence feed, not verified ad spend or a reliable forecast of launch dates.
for section in ("preorders","news","editorial_news","topical_news","meme_trends","meme_candidates"):
    data[section]=[x for x in data.get(section,[]) if not blocked_source(x)]
# Rebuild only generated records for successfully queried developers.
data["preorders"]=[g for g in data["preorders"] if not g.get("auto_ios") or
                   (g.get("developer_id") not in checked and g["ios_expected_date"]>today.isoformat())]
update_focus(data,today,upcoming)
data["updated_at"]=now.isoformat()
data["news_count"]=len(data["news"])
PATH.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
print("Saved intelligence",len(data["news"]),"articles",len(data.get("campaigns",[])),"curated campaigns")
