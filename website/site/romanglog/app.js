(() => {
'use strict';
const $=id=>document.getElementById(id), API='/romanglog/api', fmt=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'});
let today=fmt.format(new Date()),day=today,generation=0,cursor='',events=[],ids=new Set(),busy=false,pending=0,timer;
const time=at=>at.slice(11,16), nearBottom=()=>window.innerHeight+window.scrollY>=document.documentElement.scrollHeight-140;
const node=(tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el;};
function navigation(){ $('date').value=day;$('date').max=today;$('prev').disabled=day<='2026-11-29';$('next').disabled=day>=today;$('today').disabled=day===today;$('dayLabel').textContent=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'long',day:'numeric',weekday:'long'}).format(new Date(day+'T12:00:00+09:00')); }
function renderEvent(e,previous){
 if(e.kind==='chat'){
  const group=previous?.kind==='chat'&&previous.uuid===e.uuid&&previous.name===e.name&&(new Date(e.at)-new Date(previous.at))<300000;
  const row=node('article','message'+(group?' continued':'')),avatar=node('div','avatar');avatar.setAttribute('aria-hidden','true');
  for(const cls of ['face','hat']){const img=node('img',cls);img.alt='';img.loading='lazy';img.src=API+'/skin/'+e.uuid+'.png';img.addEventListener('error',()=>img.remove());avatar.append(img);}
  const content=node('div','content'),meta=node('div','meta'),stamp=node('time','',time(e.at));stamp.dateTime=e.at;meta.append(node('span','name',e.name),stamp);content.append(meta,node('p','text',e.text));row.append(avatar,content);return row;
 }
 const special=['anomaly','advancement','death'].includes(e.kind),row=node('article','event'+(special?' special':'')),stamp=node('time','',time(e.at));stamp.dateTime=e.at;
 const phrases={join:'님이 접속했습니다.',leave:'님이 퇴장했습니다.',advancement:'님이 발전과제를 달성했습니다 · ',death:'님의 모험에 위기가 찾아왔습니다 · ',anomaly:'님에게 이상현상이 발생했습니다 · '};
 row.append(node('span','symbol',({join:'↳',leave:'↗',advancement:'✧',anomaly:'✦',death:'◇'})[e.kind]||'·'),stamp,node('span','',e.name+' '+phrases[e.kind]+(special?e.text:'')));return row;
}
function compare(a,b){return a.at.localeCompare(b.at)||a.id.localeCompare(b.id);}
function append(rows){
 const timeline=$('timeline');
 for(const e of rows){
  if(ids.has(e.id))continue;
  let lo=0,hi=events.length;
  while(lo<hi){const mid=(lo+hi)>>>1;if(compare(events[mid],e)<0)lo=mid+1;else hi=mid;}
  const next=timeline.children[lo];
  timeline.insertBefore(renderEvent(e,events[lo-1]),next||null);
  if(next)next.replaceWith(renderEvent(events[lo],e));
  events.splice(lo,0,e);ids.add(e.id);
 }
 $('count').textContent=events.length?events.length+'개의 기록':'';
 $('empty').hidden=events.length>0;
}
async function load(reset=false){
 const token=reset?++generation:generation;if(!reset&&busy)return;busy=true;
 const oldDay=day;let initial=reset,wasBottom=nearBottom();
 if(reset){cursor='';events=[];ids.clear();pending=0;$('latest').hidden=true;$('timeline').replaceChildren();$('empty').hidden=true;$('count').textContent='';navigation();$('timeline').setAttribute('aria-busy','true');}
 try{
  let more=true,newTotal=0;
  while(more){
   const res=await fetch(API+'/events?date='+day+(cursor?'&after='+encodeURIComponent(cursor):''),{cache:'no-store',signal:AbortSignal.timeout(12000)});if(!res.ok)throw Error('unavailable');const data=await res.json();if(token!==generation||oldDay!==day)return;
   if(data.reset){events=[];ids.clear();pending=0;newTotal=0;$('timeline').replaceChildren();$('latest').hidden=true;}
   today=data.today;navigation();append(data.events);newTotal+=data.events.length;cursor=data.cursor;more=data.more;
   const stale=!data.lastScan||Date.now()-new Date(data.lastScan)>30000;
   $('live').classList.toggle('offline',!data.healthy||stale);$('live').replaceChildren(node('i'),document.createTextNode(data.healthy&&!stale?'새 이야기를 받고 있어요':'연결 복구를 기다리고 있어요'));
  }
  $('error').hidden=true;
  if(initial){window.scrollTo(0,0);$('newCount').textContent='최신 기록으로';$('latest').hidden=events.length===0;}else if(newTotal){pending+=newTotal;$('newCount').textContent='새 이야기 '+pending+' · 아래로';$('latest').hidden=false;}
 }catch(e){if(token===generation){$('error').hidden=false;$('live').classList.add('offline');$('live').replaceChildren(node('i'),document.createTextNode('잠시 연결이 끊겼어요'));}}
 finally{if(token===generation){busy=false;$('timeline').setAttribute('aria-busy','false');clearTimeout(timer);timer=setTimeout(()=>{if(!document.hidden)load();else schedule();},5000);}}
}
function schedule(){clearTimeout(timer);timer=setTimeout(()=>{if(!document.hidden)load();else schedule();},5000);}
function choose(value){if(!/^\d{4}-\d\d-\d\d$/.test(value)||value<'2026-11-29'||value>today)return;day=value;load(true);}
function shift(n){const d=new Date(day+'T12:00:00+09:00');d.setUTCDate(d.getUTCDate()+n);choose(fmt.format(d));}
$('prev').onclick=()=>shift(-1);$('next').onclick=()=>shift(1);$('today').onclick=()=>choose(today);$('date').onchange=e=>choose(e.target.value);
$('latest').onclick=()=>{window.scrollTo({top:document.documentElement.scrollHeight,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});pending=0;$('newCount').textContent='최신 기록으로';$('latest').hidden=true;};
window.addEventListener('scroll',()=>{if(events.length&&!nearBottom())$('latest').hidden=false;},{passive:true});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)load();});load(true);
})();
