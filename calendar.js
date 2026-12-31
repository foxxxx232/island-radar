// Calendar dates are Taiwan civil dates. A date supplied by a store is not a server launch.
function createReleaseCalendar({state,view,render,header,escapeHtml:h,url,publisherWatch}){
 const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei'}).format(new Date());
 const monthLabel=m=>m.slice(0,4)+' 年 '+Number(m.slice(5))+' 月';
 const monthOf=d=>d.slice(0,7);
 const markets={tw:'台灣',hk:'香港',mo:'澳門'};
 const tags={expected:'預計上架',preorder:'開放預約',launch:'正式上線',store:'商店上架',pending:'待確認'};
 const compare=(a,b)=>a.localeCompare(b,'zh-Hant');
 const names=g=>[g.game,g.publisher,g.seller,g.genre,g.simplified,...(g.aliases||[]),...(g.brands||[]),...(g.signals||[]),g.appmagic?.title,g.app_id,g.gp_id,g.gp_title,g.gp_publisher].join(' ');
 const normal=s=>s.normalize('NFKC').toLowerCase().replace(/[\p{P}\s]/gu,'');
 const region=g=>(g.regions||[]).map(k=>markets[k]).filter(Boolean).join('、')||'地區待核實';
 const feed=()=>state.calendar?.games||[];
 const option=(v,name,sel)=>`<option value="${h(v)}" ${v===sel?'selected':''}>${h(name)}</option>`;
 const chip=(type,text)=>`<span class="rc-label ${type}">${h(text)}</span>`;
 const icon=g=>`<span class="rc-icon" aria-hidden="true">${h(Array.from(g.game)[0])}${g.icon?`<img loading="lazy" alt="" src="${url(g.icon)}" onerror="this.remove()">`:''}</span>`;
 const link=(to,label)=>to&&url(to)!=='#'?`<a href="${url(to)}" target="_blank" rel="noopener noreferrer">${h(label)} ↗</a>`:'';
 const dateValid=d=>/^\d{4}-\d{2}-\d{2}$/.test(d||'');
 const priority=g=>g.focus?0:g.pick?1:/[\u3400-\u9fff]/.test(g.game)?2:3;
 const diff=g=>g.qimai_date&&g.apple_date&&g.qimai_date!==g.apple_date;
 function milestones(g,now){
  const events=[];
  function add(date,type,label){
   if(!dateValid(date))return;
   const existing=events.find(x=>x.date===date&&x.type===type);
   if(existing)existing.label+='、'+label;
   else events.push({date,type,label});
  }
  add(g.registration_date,'preorder','開放預約');
  add(g.ios_preorder_date,'preorder','iOS 預訂');
  add(g.gp_preorder_date,'preorder','Google Play 預註冊');
  add(g.ios_release_date,'store','iOS 已上架');
  add(g.launch_date,'launch',g.launch_date<=now?'正式上線':'預定開服');
  if(!g.launch_date&&!g.ios_release_date){
   add(g.ios_expected_date,'expected','iOS 預計上架');
   add(g.gp_expected_date,'expected','Google Play 預計上架');
   if(![g.ios_expected_date,g.gp_expected_date].includes(g.expected_date))add(g.expected_date,'expected','預計上市');
  }
  return events.sort((a,b)=>compare(a.date,b.date));
 }
 function describe(g,index,now){
  const events=milestones(g,now);
  const main=events.find(e=>e.type==='launch')||events.find(e=>e.type==='store')||
    events.find(e=>e.type==='expected'&&e.date>=now)||events.find(e=>e.type==='expected');
  const released=main&&['launch','store'].includes(main.type)&&main.date<=now;
  const overdue=main?.type==='expected'&&main.date<now;
  const month=g.expected_month||'';
  const date=main?.date||month;
  const stage=released?'released':date&&!overdue&&date.slice(0,7)>=monthOf(now)?'soon':'pending';
  const label=overdue?'日期待複核':main?.label||(month?'日期未定':'上架日待定');
  const current=checked=>dateValid(checked)&&Date.parse(now)-Date.parse(checked)<=86400000;
  const ios=!!(g.ios_url&&!g.ios_release_date&&current(g.apple_checked)&&g.apple_date>now&&g.ios_expected_date===g.apple_date);
  const googleplay=!!(g.gp_url&&g.gp_status==='preregister'&&current(g.gp_checked));
  const store=ios&&googleplay?'dual':googleplay?'googleplay':ios?'ios':'';
  return {g,index,events,date,stage,label,ios,googleplay,store,type:overdue?'pending':main?.type||'pending'};
 }
 const stores={ios:'iOS 預訂',googleplay:'Google Play 預訂',dual:'雙商店預訂'};
 const badge=r=>r.store?`<span class="rc-badge ${r.store}">${stores[r.store]}</span>`:'';
 const groups={all:'全部',soon:'即將上架',...stores,focus:'★ 重點廠商',pick:'精選',pending:'日期待定',released:'已上架',qimai:'七麥預訂'};
 const byScope=(r,k)=>k==='all'||r.stage===k||r.store===k||k==='ios'&&r.ios||k==='googleplay'&&r.googleplay||
   k==='focus'&&r.g.focus||k==='pick'&&r.g.pick||k==='qimai'&&!!r.g.qimai_date;
 const empty=()=>'<div class="rc-empty">沒有符合的產品。<button data-rc="clear">清除篩選</button></div>';
 const defaults=()=>({month:'',day:'',query:'',scope:'all',market:'all',genre:'all',mode:'month'});
 let filters=defaults();
 function route(){
  filters=defaults();
  const [,part]=location.hash.split('/');
  if(/^20[0-9]{2}-(0[1-9]|1[012])$/.test(part))filters.month=part;
  if(part==='list'||Object.hasOwn(groups,part)){
   filters.mode='list';
   if(part!=='list')filters.scope=part;
  }
 }
 route();
 function updateHash(){
  const suffix=filters.mode==='list'?'/'+(filters.scope==='all'?'list':filters.scope):filters.month?'/'+filters.month:'';
  history.replaceState(null,'','#bookings'+suffix);
 }
 function sortRows(a,b){
  const score={soon:0,pending:1,released:2};
  return score[a.stage]-score[b.stage]||
   (a.stage==='released'?compare(b.date,a.date):compare(a.date||'9999',b.date||'9999'))||
   priority(a.g)-priority(b.g)||compare(a.g.game,b.g.game);
 }
 function line(r,mini=false,event=null){
  const {g,index}=r;
  const date=event?.date||r.date;
  const showDate=date?(date.length===7?Number(date.slice(5))+' 月內':date.slice(5).replace('-','/')):'未定';
  const type=event?.type||r.type;
  const note=r.store==='dual'&&!g.gp_expected_date?'Google Play 上架日待定':
    g.gp_status==='released'?'Google Play 已上架':
    g.qimai_date?(diff(g)?'七麥 / Apple 日期不同':g.apple_checked?'七麥 · Apple':'七麥 · 尚待複核'):g.source||'其他';
  return `<button class="rc-entry ${mini?'mini':''}" data-game="${index}" type="button">
   <span class="rc-when">${!mini&&date?'<small>'+h(date.slice(0,4))+'</small>':''}${h(showDate)}</span>
   ${icon(g)}
   <span class="rc-identity"><b>${g.focus?'<span class="rc-star">★ </span>':''}${h(g.game)}</b>${mini?'':badge(r)}<small>${h(g.publisher||'開發商待查')}</small></span>
   ${mini?'':`<span class="rc-genre">${h(g.genre||'類型待確認')}<small>${h(region(g))}</small></span>`}
   <span class="rc-state">${mini?badge(r):''}${chip(type,event?.label||r.label)}${!mini&&g.expected_date&&g.ios_expected_date&&g.expected_date!==g.ios_expected_date?'<small>iOS 預計 '+h(g.ios_expected_date)+'</small>':''}${!mini?`<small>${h(note)}</small>`:''}</span>
   ${mini?'':'<span class="rc-next">›</span>'}</button>`;
 }
 function listView(rows){
  return `<section class="rc-list"><div class="rc-list-head"><b>跨月清單 · ${rows.length} 款</b><span>兩個商店篩選均含雙商店預訂 · 上架日分開標示</span></div>
   ${rows.length?rows.map(r=>line(r)).join(''):empty()}</section>`;
 }
 function calendar(rows,now){
  const undated=rows.filter(r=>!r.date&&r.googleplay);
  const events=rows.flatMap(r=>r.events.map(e=>({r,e})));
  const monthIndex=new Map();
  for(const r of rows){
   const dates=[r.date,...r.events.map(e=>e.date)].filter(Boolean);
   for(const m of new Set(dates.map(monthOf)))monthIndex.set(m,(monthIndex.get(m)||0)+1);
  }
  const months=[...monthIndex.keys()].sort();
  const m=filters.month||(rows.find(x=>x.stage==='soon')?.date||rows.find(x=>x.date)?.date||now).slice(0,7);
  const [year,num]=m.split('-').map(Number);
  const iso=(offset,d=1)=>new Date(Date.UTC(year,num-1+offset,d)).toISOString().slice(0,10);
  const start=(new Date(m+'-01T00:00:00Z').getUTCDay()+6)%7;
  const days=new Date(Date.UTC(year,num,0)).getUTCDate();
  const perDay=new Map();
  const inMonth=new Map();
  for(const {r,e} of events){
   if(monthOf(e.date)!==m)continue;
   if(!perDay.has(e.date))perDay.set(e.date,new Map());
   perDay.get(e.date).set(r.index,{r,e});
   inMonth.set(r.index,{r,e});
  }
  for(const r of rows)if(r.date===m)inMonth.set(r.index,{r,e:null});
  const byPriority=(a,b)=>priority(a.r.g)-priority(b.r.g)||compare(a.r.g.game,b.r.g.game);
  const day=filters.day&&perDay.has(filters.day)?filters.day:'';
  const items=day?[...perDay.get(day).values()].sort(byPriority):[...inMonth.values()].sort((a,b)=>
   Math.min(2,priority(a.r.g))-Math.min(2,priority(b.r.g))||compare(a.e?.date||'9999',b.e?.date||'9999')||byPriority(a,b));
  const cells=Array.from({length:Math.ceil((start+days)/7)*7},(_,i)=>{
   const n=i+1-start, d=iso(0,n);
   if(n<1||n>days)return '<div class="rc-out" aria-hidden="true"></div>';
   const titles=[...(perDay.get(d)?.values()||[])].sort(byPriority);
   const size=titles.length;
   return `<div class="rc-day ${d===day?'chosen':''} ${d===now?'today':''}">
    <button data-day="${d}" class="rc-date" aria-pressed="${d===day}" aria-label="${d}，${size} 款" ${size?'':'disabled'}><span>${n}</span>${size?`<small>${size} 款</small>`:''}</button>
    ${titles.slice(0,2).map(({r,e})=>`<button data-game="${r.index}" class="rc-item ${e.type}" aria-label="${h([r.g.game,stores[r.store]].filter(Boolean).join(' · '))}" title="${h([r.g.game,stores[r.store],e.label].filter(Boolean).join(' · '))}">${icon(r.g)}<span class="rc-cell-title">${r.g.focus?'★ ':''}${h(r.g.game)}</span>${badge(r)}</button>`).join('')}
    ${size>2?`<button class="rc-more" data-day="${d}">＋${size-2} 款</button>`:''}
   </div>`;
  }).join('');
  const targets=[...new Set([m,...months,monthOf(now)])].sort();
  const nearby=months.find(x=>x>m)||months.at(-1);
  const relative=(offset,mark)=>`<button class="rc-arrow" data-month="${monthOf(iso(offset))}" aria-label="${offset<0?'上':'下'}個月">${mark}</button>`;
  return `<section class="rc-split">
   <div class="rc-cal">
    <div class="rc-month"><div>${relative(-1,'‹')}<select id="rcMonth" aria-label="選擇月份">${targets.map(t=>option(t,monthLabel(t)+(t===m?'':' · '+(monthIndex.get(t)||0)+' 款'),m)).join('')}</select>${relative(1,'›')}
     <button class="rc-today" data-month="${monthOf(now)}">本月</button></div>
     <div class="rc-key">${['preorder','expected','store','launch'].map(k=>`<span class="${k}">${tags[k]}</span>`).join('')}</div>
    </div>
    ${undated.length?`<div class="rc-undated"><strong>日期待定</strong>${undated.map(r=>`<button data-game="${r.index}">${icon(r.g)}${h(r.g.game)} ${badge(r)}<span aria-hidden="true">›</span></button>`).join('')}</div>`:''}
    <div class="rc-grid">${Array.from('一二三四五六日',w=>'<div class="rc-week">週'+w+'</div>').join('')}${cells}</div>
   </div>
   <aside class="rc-agenda">
    <div class="rc-agenda-head"><div><b>${day?Number(day.slice(5,7))+' 月 '+Number(day.slice(-2))+' 日':num+' 月動態'} <em>${items.length} 款</em></b>
      <small>${day?'點選產品查看商店及來源':'重點廠商與精選優先 · 點日期看當天'}</small></div>
     ${day?`<button data-month="${m}">整月</button>`:'<button data-mode="list">跨月 ›</button>'}
    </div>
    <div class="rc-scroll">${items.length?items.map(({r,e})=>line(r,true,e)).join(''):`<div class="rc-empty">本月尚無排程。${nearby?`<button data-month="${nearby}">前往 ${monthLabel(nearby)}</button>`:'<button data-mode="list">查看跨月清單</button>'}</div>`}</div>
   </aside></section>`;
 }
 function page(){
  const now=today(),f=filters,meta=state.calendar;
  const all=feed().map((g,i)=>describe(g,i,now));
  const rows=all.filter(r=>{
   const g=r.g,category=(g.genre||'')+' '+g.game;
   const genre={RPG:/角色扮演|RPG/i,MMO:/MMO/i,策略:/策略|SLG/i}[f.genre];
   return (f.market==='all'||g.regions?.includes(f.market))&&
     (f.genre==='all'||(genre?genre.test(category):category.includes(f.genre)))&&normal(names(g)).includes(normal(f.query));
  });
  const results=rows.filter(r=>byScope(r,f.scope)).sort(sortRows);
  const modes=[['month','月曆'],['list','跨月清單']];
  const subtitle=meta?`台灣市場 · App Store 與 Google Play · 日曆更新 ${h(meta.sync_date)}`:'預訂清單載入失敗，請重新刷新。';
  if(!meta)return header('遊戲發行行事曆',subtitle);
  return header('遊戲發行行事曆',subtitle)+`<div class="rc">
   <div class="rc-bar">
    <div class="rc-modes">${modes.map(([k,label])=>`<button data-mode="${k}" aria-pressed="${f.mode===k}">${label}</button>`).join('')}</div>
    <input id="intelBookingSearch" type="search" aria-label="搜尋遊戲或廠商" placeholder="搜尋遊戲、廠商、App ID 或套件名稱" value="${h(f.query)}">
    <select id="intelBookingRegion" aria-label="地區">${Object.entries({all:'全部地區',...markets}).map(([k,v])=>option(k,v,f.market)).join('')}</select>
    <select id="intelBookingType" aria-label="類型">${['all','RPG','MMO','策略','動作','冒險','卡牌','模擬','休閒','解謎','競速','運動','音樂','桌遊','博弈','家庭','文字','知識問答'].map(k=>option(k,k==='all'?'全部類型':k,f.genre)).join('')}</select>
    <button data-rc="clear">重設</button>
   </div>
   <div class="rc-tabs">${Object.entries(groups).filter(([k])=>k===f.scope||all.some(r=>byScope(r,k))).map(([k,v])=>`<button data-scope="${k}" ${k==='ios'||k==='googleplay'?'title="包含雙商店預訂"':''} aria-pressed="${k===f.scope}">${v} <b>${rows.filter(r=>byScope(r,k)).length}</b></button>`).join('')}</div>
   ${!results.length?empty():f.mode==='month'?calendar(results,now):listView(results)}
   <p class="rc-foot">收錄重點廠商、編輯精選、台灣發行報導及近期進入台灣 iOS 遊戲暢銷榜前 100 名的產品。★ 代表觀察名單匹配。雙商店預訂表示兩邊都開放預訂，上架日可能不同，開服以官方公告為準。<br>${link(meta.qimai_url,'七麥預訂監控')}（${h(meta.qimai_observed)}） · ${link(meta.gp_collection_url,'Google Play 台灣預先註冊專區')}</p>
   <details><summary>查看重點廠商名單（${state.intel?.publisher_watch?.length||0}）</summary>${publisherWatch()}</details></div>`;
 }
 function storeCards(r){
  const {g}=r;
  if(!r.store&&!g.gp_status)return '';
  function card(href,name,status,checked,alert){
   if(!href||url(href)==='#')return '';
   return `<a href="${url(href)}" target="_blank" rel="noopener noreferrer">
    <strong>${name} ↗</strong><span>${h(status)}</span>
    ${checked?`<small>${alert?'上次核對':'台灣核對'} ${h(checked)}${alert?' · 待複核':''}</small>`:''}</a>`;
  }
  return `<div class="rc-store-links">
   ${card(g.ios_url,'App Store',r.ios?'開放預訂':g.ios_release_date?'已上架':'預訂待確認',g.apple_checked)}
   ${card(g.gp_url,'Google Play',r.googleplay?'開放預訂'+(g.gp_expected_date?'':' · 上架日待定'):
      g.gp_status==='released'?'已上架':'預訂待確認',g.gp_checked,g.gp_recheck)}
  </div>`;
 }
 function detail(index){
  const g=feed()[index];if(!g)return;
  const r=describe(g,index,today()), am=g.appmagic;
  const dialog=document.createElement('dialog');
  dialog.className='rc-dialog';
  dialog.setAttribute('aria-label',g.game);
  const facts=[
   ...r.events.map(e=>[e.label,e.date]),
   ...(g.expected_month&&!g.launch_date?[['媒體預計上線月份',g.expected_month]]:[]),
   ...(diff(g)?[['七麥原列日期',g.qimai_date]]:[]),
   ...(g.detected_at&&!g.registration_date?[['首次報導',g.detected_at]]:[])
  ];
  const cards=storeCards(r);
  const links=[[g.ios_url,'App Store'],[g.gp_url,'Google Play'],[g.qimai_url,'七麥詳情'],[g.official_url,'官方網站'],
   [g.fb_url,'官方 FB'],[g.preorder_url,'預約頁'],[g.teaser_url,'預熱頁'],[g.launch_date_source,'上市公告'],
   [g.registration_date_source,'預約來源'],[g.expected_date_url,'預計日期來源'],[g.reward_source,'獎勵公告'],[g.url,'情報來源']];
  const seen=new Set(cards?[g.ios_url,g.gp_url]:[]);
  const mediaDiff=g.ios_expected_date&&g.expected_date&&g.ios_expected_date!==g.expected_date;
  dialog.innerHTML=`<div class="rc-dhead">${icon(g)}<div><small>${g.focus?'★ 重點廠商 · ':''}${h(region(g))} · ${h(g.genre||'遊戲')}</small>
   <h2>${h(g.game)} ${badge(r)}</h2><span>${h(g.publisher)}${g.app_id?' · ID '+h(g.app_id):''}</span></div><button data-close aria-label="關閉詳情" autofocus>×</button></div>
   <div class="rc-dbody">
   ${cards}
   <div class="rc-facts">${facts.map(([title,date])=>`<div><small>${h(title)}</small><strong>${h(date)}</strong></div>`).join('')||(cards?'':'上市日期待確認')}</div>
   ${diff(g)||mediaDiff?`<p class="rc-warning">${mediaDiff?'媒體預計上市日與 iOS 商店排程不同，兩個日期分別標示。':'七麥與 Apple 日期不同，月曆採用 Apple 記錄。'}請以官方開服公告為準。</p>`:''}
   ${!cards?`<p>${h(r.stage==='pending'?r.label:g.status||r.label)} · ${h(g.source)}${g.apple_checked?' · Apple 台灣核對於 '+h(g.apple_checked):g.qimai_date?' · Apple 尚未核實':''}</p>`:
      g.url!==g.ios_url&&g.url!==g.gp_url?`<p>其他來源 · ${h(g.source)}</p>`:''}
   ${g.gp_publisher&&normal(g.gp_publisher)!==normal(g.publisher||'')?`<p>Google Play 開發者 · ${h(g.gp_publisher)}</p>`:''}
   ${g.selection_reason?'<p>收錄依據：'+h(g.selection_reason)+'</p>':''}
   ${g.brands?.length?'<p>觀察名單比對：'+h(g.brands.join('、'))+'（帳號或產品名稱相符）</p>':''}
   ${g.evidence&&!g.launch_date&&!g.ios_release_date?'<p>'+h(g.evidence)+'</p>':''}
   ${am?`<p>${link(am.url,'AppMagic 台灣 iOS 遊戲免費榜')} · ${h(am.date)} 第 ${h(am.rank)} 名 · ${h(am.title)}</p>`:''}
   ${[[g.positioning,'遊戲定位'],[g.slogan,'宣傳語'],[g.store_excerpt,'商店簡介節錄'],[g.rewards,'事前預約獎勵'],[g.reservation_count,'預約人數']].filter(([v])=>v).map(([v,k])=>`<h3>${k}</h3><p>${h(v)}</p>`).join('')}
   <div class="rc-shots">${(g.screenshots||[]).slice(0,5).map((s,i)=>`<button data-zoom="${url(s)}"><img src="${url(s)}" alt="放大商店圖 ${i+1}"></button>`).join('')}</div>
   <div class="intel-links">${links.map(([to,label])=>{if(seen.has(to))return '';seen.add(to);return link(to,label)}).join('')}</div></div>`;
  document.body.append(dialog);
  dialog.addEventListener('close',()=>dialog.remove());
  dialog.onclick=e=>{
   const shot=e.target.closest('[data-zoom]');
   if(shot){
    const z=document.createElement('dialog');z.className='rc-zoom';
    z.innerHTML=`<img alt="點選關閉" src="${url(shot.dataset.zoom)}">`;
    document.body.append(z);z.onclick=()=>z.close();z.onclose=()=>z.remove();z.showModal();
   }else if(e.target===dialog||e.target.closest('[data-close]'))dialog.close();
  };
  dialog.showModal();
 }
 function update(patch,filtering=false){
  Object.assign(filters,{day:''},filtering?{mode:'list',month:''}:{},patch);
  updateHash();
  render();
 }
 view.addEventListener('click',e=>{
  if(state.page!=='bookings')return;
  const button=e.target.closest('.rc button')||e.target.closest('.rc-day')?.querySelector('.rc-date:enabled');
  if(!button)return;
  const d=button.dataset;
  if(d.game!=null)detail(Number(d.game));
  else if(d.rc==='clear')update(defaults());
  else if(d.mode)update({mode:d.mode});
  else if(d.scope)update({scope:d.scope,month:'',mode:d.scope==='all'?filters.mode:'list'});
  else if(d.month)update({month:d.month});
  else if(d.day){
   const chosen=d.day===filters.day?'':d.day;
   update({month:monthOf(d.day),day:chosen});
   if(chosen&&matchMedia('(max-width:1100px)').matches)view.querySelector('.rc-agenda')?.scrollIntoView({block:'start'});
  }
 });
 view.addEventListener('change',e=>{
  if(state.page!=='bookings')return;
  const val=e.target.value;
  if(e.target.id==='rcMonth')update({month:val});
  if(e.target.id==='intelBookingRegion')update({market:val},true);
  if(e.target.id==='intelBookingType')update({genre:val},true);
 });
 function search(query){update({query},true)}
 view.addEventListener('input',e=>{
  if(e.target.id!=='intelBookingSearch'||e.isComposing)return;
  const {value,selectionStart,selectionEnd}=e.target;
  search(value);
  const input=view.querySelector('#intelBookingSearch');
  input.focus({preventScroll:true});
  input.setSelectionRange(selectionStart,selectionEnd);
 });
 view.addEventListener('compositionend',e=>{
  if(e.target.id==='intelBookingSearch')e.target.dispatchEvent(new Event('input',{bubbles:true}));
 });
 return {page,route,search,count:()=>feed().length,market:()=>filters.market,setMarket:market=>update({market},true)};
}
