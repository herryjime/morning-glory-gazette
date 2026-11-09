const pages=['weather','calendar','news','news-detail','word','picture'];
function showPage(){const name=location.hash.slice(1);const active=pages.includes(name)?name:'weather';for(const page of pages)document.getElementById(page).hidden=page!==active;document.querySelectorAll('[data-page]').forEach(a=>{const selected=a.dataset.page===(active==='news-detail'?'news':active);a.classList.toggle('active',selected);if(selected)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});window.scrollTo(0,0)}
window.addEventListener('hashchange',showPage);showPage();
const parts=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'numeric',day:'numeric',weekday:'long'}).formatToParts(new Date()),part=k=>parts.find(x=>x.type===k)?.value||'';
document.querySelector('#today-label').textContent=`${part('month')}月${part('day')}日 ${part('weekday')} · 北京时间`;document.querySelector('#day-number').textContent=part('day').padStart(2,'0');document.querySelector('#weekday').textContent=part('weekday');document.querySelector('#full-date').textContent=`${part('year')}年${part('month')}月${part('day')}日`;
let currentWord='';
async function loadWord(random=false){
 const status=document.querySelector('#word-status');
 status.textContent='正在获取单词…';
 try {
  const url=random?`/api/v1/word/random?exclude=${encodeURIComponent(currentWord)}`:'/api/v1/word/today';
  const res=await fetch(url);if(!res.ok)throw Error();const {data}=await res.json();currentWord=data.word||'';
  const values={'word-name':data.word,'word-phonetic':[data.pronunciation,data.part_of_speech].filter(Boolean).join(' · '),'word-meaning':data.meaning,'word-example':data.example,'word-translation':data.example_translation};
  for(const [id,value] of Object.entries(values))document.getElementById(id).textContent=value||'暂无';
  document.querySelector('#word-source').textContent=data.source||'词库数据';status.textContent=random?'已换一个单词':'今日单词已更新';
 }catch{status.textContent='暂时无法获取单词，请稍后再试。'}
}
loadWord();
let weatherRequest=0;
function showCityError(message){const dialog=document.querySelector('#city-dialog');document.querySelector('#city-dialog-message').textContent=message;if(!dialog.open)dialog.showModal();}
async function loadWeather(city, showError = false) {
 const requestId=++weatherRequest,status=document.querySelector('#weather-status');status.textContent='正在查询天气…';
 try{const res=await fetch(`/api/v1/weather?city=${encodeURIComponent(city)}`);const body=await res.json();if(requestId!==weatherRequest)return;
 if(!res.ok){if(showError && [400,404,422].includes(res.status)){showCityError('输入有误、没有找到该城市，或当前数据源暂不支持。请检查后重试。');status.textContent='城市未找到或暂不支持，请重新输入。';return}throw Error(body.message||'天气服务暂不可用')}
 const data=body.data;document.querySelector('#weather-city').textContent=data.city||city;
 document.querySelector('#temperature').textContent=data.now?.temperature==null?'—':`${data.now.temperature}°`;
 document.querySelector('#weather-description').textContent=data.today?.condition||'暂无天气状况';
 status.textContent=`${data.source ? '数据来源：'+data.source+' · ' : ''}${data.updated_at ? '更新于 '+data.updated_at : '天气已更新'}`;
 }catch(error){if(requestId===weatherRequest)status.textContent='天气服务暂时不可用，请检查网络后重试。';}
}
document.querySelector('#city-form').addEventListener('submit',e=>{e.preventDefault();const city=document.querySelector('#city-input').value.trim();if(!city||!/[\u3400-\u9fffA-Za-z]/.test(city)||!/^[\u3400-\u9fffA-Za-z\s,，/\-]{1,30}$/.test(city)){showCityError('请输入有效的城市名称，例如成都或北京。');return}loadWeather(city,true)});
loadWeather('成都');
async function loadNews(){
 const list=document.querySelector('#news-list'),button=document.querySelector('#refresh-news');
 button.disabled=true;list.classList.remove('news-results');list.replaceChildren();
 const status=document.createElement('p');status.setAttribute('role','status');status.textContent='正在获取最新资讯…';list.append(status);
 try{
  const res=await fetch('/api/v1/news');if(!res.ok)throw Error();const {data}=await res.json();
  if(!Array.isArray(data)||!data.length){status.textContent='暂时没有新闻，请稍后再试。';return}
  list.replaceChildren();list.classList.add('news-results');
  for(const item of data){
   const row=document.createElement('article');row.className='news-item';
   const title=document.createElement('button');title.type='button';title.className='news-title';title.textContent=item.title||'无标题';
   title.addEventListener('click',()=>openNewsDetail(item));
   const meta=document.createElement('p');let when='时间未知';
   if(item.fetched_at){const date=new Date(item.fetched_at);if(!isNaN(date))when=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}).format(date);}
   meta.textContent=`${item.source||'百度热搜'} · ${when} 更新`;
   row.append(title,meta);list.append(row);
  }
 }catch{status.textContent='暂时无法获取新闻，请检查网络后重试。'}finally{button.disabled=false}
}
document.querySelector('#refresh-news').addEventListener('click',loadNews);loadNews();

function openNewsDetail(item){
 document.querySelector('#detail-title').textContent=item.title||'无标题';
 const date=item.fetched_at?new Date(item.fetched_at):null;
 const updated=date&&!isNaN(date)?new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'long',day:'numeric',hour:'2-digit',minute:'2-digit'}).format(date)+' 更新':'更新时间未知';
 document.querySelector('#detail-meta').textContent=`${item.source||'百度热搜'} · ${updated}`;
 document.querySelector('#detail-summary').textContent=item.summary?.trim()||'该热点暂未提供摘要，可通过下方链接查看更多相关报道。';
 const link=document.querySelector('#detail-link');link.removeAttribute('href');
 try{const url=new URL(item.url);if(url.protocol==='https:'&&['m.baidu.com','www.baidu.com'].includes(url.hostname))link.href=url.href}catch{}
 link.hidden=!link.hasAttribute('href');location.hash='news-detail';
}
document.querySelector('#back-news').addEventListener('click',()=>{location.hash='news'});

async function loadCalendar(){
 const name=document.querySelector('#holiday-name'),subtitle=document.querySelector('#holiday-subtitle'),count=document.querySelector('#holiday-count'),unit=document.querySelector('#holiday-unit'),status=document.querySelector('#calendar-status');
 try{const res=await fetch('/api/v1/calendar/today');if(!res.ok)throw Error();const {data}=await res.json();const h=data.next_holiday;
 if(h){name.textContent=h.name;subtitle.textContent=h.end_date?`${h.date} 至 ${h.end_date}`:`${h.date} · 法定节日`;count.textContent=h.in_progress?'假期中':String(h.days_left);unit.textContent=h.in_progress?'':'天后';status.textContent=h.end_date?`来源：${h.source}`:'具体放假与调休安排以官方通知为准。';}
 else{name.textContent='暂无已核实的节日';subtitle.textContent='请以官方通知为准';count.textContent='—';unit.textContent='';status.textContent='后续年份的假期安排尚未收录。';}}
 catch{name.textContent='暂时无法获取节日信息';subtitle.textContent='请稍后重试';count.textContent='—';unit.textContent='';status.textContent='当前按北京时间显示日期。';}
}
loadCalendar();
const dayBase=new Date(Date.UTC(Number(part('year')),Number(part('month'))-1,Number(part('day'))));
let weekOffset=0,dayRequest=0;const holidayCache=new Map();
const dayIso=d=>`${d.getUTCFullYear()}-${String(d.getUTCMonth()+1).padStart(2,'0')}-${String(d.getUTCDate()).padStart(2,'0')}`;
async function chooseDate(date,button){
 const selected=document.querySelector('#selected-date');document.querySelectorAll('.day-strip button').forEach(el=>{el.classList.remove('selected');el.setAttribute('aria-pressed','false')});button.classList.add('selected');button.setAttribute('aria-pressed','true');
 const token=++dayRequest,key=dayIso(date),year=date.getUTCFullYear();selectedTaskDate=key;document.querySelector('#task-date-label').textContent=key===dayIso(dayBase)?'今天':`${date.getUTCMonth()+1}月${date.getUTCDate()}日`;loadTasks();selected.replaceChildren();const label=document.createElement('span'),text=document.createElement('strong');label.textContent=key===dayIso(dayBase)?'今天':`${date.getUTCMonth()+1}月${date.getUTCDate()}日`;text.textContent='正在查看这一天…';selected.append(label,text);
 try{let payload=holidayCache.get(year);if(!payload){const res=await fetch(`/api/v1/calendar/holidays?year=${year}`);if(!res.ok)throw Error();payload=(await res.json()).data;holidayCache.set(year,payload)}if(token!==dayRequest)return;const item=(payload.holidays||[]).find(h=>h.day===key);text.textContent=item?`${item.name||''} · ${item.day_type}`:payload.covered_years?.includes(year)?'这一天没有特殊放假或调休记录。':'这一天的假期安排尚未收录。';}catch{if(token===dayRequest)text.textContent='暂时无法获取假期信息，请稍后再试。'}
}
let selectedTaskDate=dayIso(dayBase),taskRequest=0;
async function taskFetch(url,options){const res=await fetch(url,options);let body;try{body=await res.json()}catch{throw Error('服务器返回异常')}if(!res.ok)throw Error(body.message||'操作失败');return body.data}
async function loadTasks(){const selected=selectedTaskDate,requestId=++taskRequest,list=document.querySelector('#task-list'),status=document.querySelector('#task-status');list.replaceChildren();document.querySelector('#task-completed').textContent='—';document.querySelector('#task-total').textContent='/ —';status.textContent='正在加载…';try{const items=await taskFetch(`/api/v1/tasks?day=${encodeURIComponent(selected)}`);if(requestId!==taskRequest)return;document.querySelector('#task-completed').textContent=items.filter(item=>item.completed).length;document.querySelector('#task-total').textContent=`/ ${items.length}`;document.querySelector('#task-progress').style.setProperty('--progress',`${items.length?items.filter(item=>item.completed).length/items.length*100:0}%`);status.textContent=items.length?'':'清单还是空的，先写下你的第一个小目标。';for(const item of items){const li=document.createElement('li');li.className='task-item';const check=document.createElement('input');check.type='checkbox';check.checked=item.completed;check.setAttribute('aria-label',`标记${item.title}为${item.completed?'未完成':'已完成'}`);const text=document.createElement('span');text.textContent=item.title;if(item.completed)text.className='done';const remove=document.createElement('button');remove.type='button';remove.textContent='删除';remove.setAttribute('aria-label',`删除任务：${item.title}`);check.addEventListener('change',async()=>{check.disabled=true;try{await taskFetch(`/api/v1/tasks/${item.id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({completed:check.checked})});if(selected===selectedTaskDate)loadTasks()}catch(error){check.checked=!check.checked;status.textContent=error.message;check.disabled=false}});remove.addEventListener('click',async()=>{remove.disabled=true;try{await taskFetch(`/api/v1/tasks/${item.id}`,{method:'DELETE'});if(selected===selectedTaskDate)loadTasks()}catch(error){status.textContent=error.message;remove.disabled=false}});li.append(check,text,remove);list.append(li)}}catch(error){if(requestId===taskRequest)status.textContent='任务加载失败，请稍后重试。'}}
document.querySelector('#task-form').addEventListener('submit',async e=>{e.preventDefault();const input=document.querySelector('#task-input'),button=e.currentTarget.querySelector('button'),status=document.querySelector('#task-status'),title=input.value.trim(),selected=selectedTaskDate;if(!title){status.textContent='请输入任务内容。';return}button.disabled=true;try{await taskFetch('/api/v1/tasks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({date:selected,title})});input.value='';if(selected===selectedTaskDate)await loadTasks();else status.textContent=`任务已添加到 ${selected}。`}catch(error){status.textContent=error.message}finally{button.disabled=false}});
function renderDays(){const strip=document.querySelector('#day-strip');strip.replaceChildren();const labels=['日','一','二','三','四','五','六'];for(let i=0;i<7;i++){const date=new Date(dayBase);date.setUTCDate(dayBase.getUTCDate()+weekOffset*7+i);const button=document.createElement('button');button.type='button';const week=document.createElement('span'),num=document.createElement('strong');week.textContent=dayIso(date)===dayIso(dayBase)?'今天':`周${labels[date.getUTCDay()]}`;num.textContent=String(date.getUTCDate());button.setAttribute('aria-label',`${date.getUTCMonth()+1}月${date.getUTCDate()}日 ${week.textContent}`);button.setAttribute('aria-pressed','false');button.append(week,num);button.addEventListener('click',()=>chooseDate(date,button));strip.append(button);if(i===0)chooseDate(date,button)}}
document.querySelector('#prev-week').addEventListener('click',()=>{weekOffset--;renderDays()});document.querySelector('#next-week').addEventListener('click',()=>{weekOffset++;renderDays()});renderDays();
