const pages=['weather','calendar','news','news-detail','word','picture'];
function showPage(){const name=location.hash.slice(1);const active=pages.includes(name)?name:'weather';for(const page of pages)document.getElementById(page).hidden=page!==active;document.querySelectorAll('[data-page]').forEach(a=>{const selected=a.dataset.page===(active==='news-detail'?'news':active);a.classList.toggle('active',selected);if(selected)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});window.scrollTo(0,0)}
window.addEventListener('hashchange',showPage);showPage();
document.querySelectorAll('[data-jump]').forEach(btn=>{btn.addEventListener('click',()=>{const target=btn.dataset.jump;if(target==='calendar-tasks'){location.hash='calendar';requestAnimationFrame(()=>document.querySelector('.task-card')?.scrollIntoView({behavior:'smooth',block:'start'}))}else{location.hash=target}})});

const parts=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'numeric',day:'numeric',weekday:'long'}).formatToParts(new Date()),part=k=>parts.find(x=>x.type===k)?.value||'';
document.querySelector('#today-label').textContent=`${part('month')}月${part('day')}日 ${part('weekday')} · 北京时间`;document.querySelector('#day-number').textContent=part('day').padStart(2,'0');document.querySelector('#weekday').textContent=part('weekday');document.querySelector('#full-date').textContent=`${part('year')}年${part('month')}月${part('day')}日`;

function safeGet(key){try{return localStorage.getItem(key)}catch{return null}}
function safeSet(key,val){try{localStorage.setItem(key,val)}catch{}}
function safeRemove(key){try{localStorage.removeItem(key)}catch{}}

let currentWord='',currentWordData=null;
async function loadWord(random=false){
 const status=document.querySelector('#word-status');
 status.textContent='正在获取单词…';
 try{
  const url=random?`/api/v1/word/random?exclude=${encodeURIComponent(currentWord)}`:'/api/v1/word/today';
  const res=await fetch(url);if(!res.ok)throw Error();const {data}=await res.json();
  currentWord=data.word||'';currentWordData=data;
  const values={'word-name':data.word,'word-phonetic':[data.pronunciation,data.part_of_speech].filter(Boolean).join(' · '),'word-meaning':data.meaning,'word-example':data.example,'word-translation':data.example_translation};
  for(const [id,value] of Object.entries(values))document.getElementById(id).textContent=value||'暂无';
  document.querySelector('#word-source').textContent=data.source||'词库数据';
  document.querySelector('#brief-word').textContent=data.word||'今日单词';
  document.querySelector('#brief-word-sub').textContent=[data.part_of_speech,data.meaning].filter(Boolean).join(' ')||'点击查看释义与例句';
  status.textContent=random?'已换一个单词':'今日单词已更新';
 }catch{
  status.textContent='暂时无法获取单词，请稍后再试。';
  document.querySelector('#brief-word').textContent='暂不可用';
 }
}
function speakEnglish(text,label){
 const status=document.querySelector('#word-status');
 if(!text){status.textContent=`暂无可朗读的${label}。`;return}
 if(!('speechSynthesis' in window)||typeof SpeechSynthesisUtterance==='undefined'){status.textContent='当前浏览器暂不支持语音朗读。';return}
 window.speechSynthesis.cancel();
 const utter=new SpeechSynthesisUtterance(text);
 utter.lang='en-US';utter.rate=0.92;
 utter.onstart=()=>{status.textContent=`正在朗读${label}…`};
 utter.onend=()=>{status.textContent=`${label}朗读完成`};
 utter.onerror=()=>{status.textContent='语音播放失败，请检查系统音量或浏览器语音设置。'};
 window.speechSynthesis.speak(utter);
}
document.querySelector('#speak-word').addEventListener('click',()=>speakEnglish(currentWordData?.word,'单词'));
document.querySelector('#speak-example').addEventListener('click',()=>speakEnglish(currentWordData?.example,'例句'));
loadWord();

const DEFAULT_CITIES=['成都','北京','上海','杭州','重庆','广州','深圳','武汉','西安','南京','天津','绵阳'];
const CITIES_STORAGE_KEY='morning_weather_cities_v1';
function loadSavedCities(){
 try{
  const parsed=JSON.parse(safeGet(CITIES_STORAGE_KEY)||'null');
  if(Array.isArray(parsed)&&parsed.length){
   const clean=[...new Set(parsed.filter(c=>typeof c==='string'&&c.trim()).map(c=>c.trim()))].slice(0,24);
   if(clean.length)return clean;
  }
 }catch{}
 return [...DEFAULT_CITIES];
}
const weatherCities=loadSavedCities();
function saveWeatherCities(){safeSet(CITIES_STORAGE_KEY,JSON.stringify(weatherCities))}

let weatherRequest=0;
function showCityError(message){const dialog=document.querySelector('#city-dialog');document.querySelector('#city-dialog-message').textContent=message;if(!dialog.open)dialog.showModal()}
function extractCityName(raw){const tokens=raw.trim().split(/[\s,，/\-]+/).filter(Boolean);const last=tokens[tokens.length-1]||'';return last.length>2&&last.endsWith('市')?last.slice(0,-1):last}
function weatherIcon(condition){if(!condition)return '☁';if(condition.includes('雷'))return 'ϟ';if(condition.includes('雪'))return '❄';if(condition.includes('雨'))return '☂';if(condition.includes('晴'))return '☀';if(condition.includes('雾'))return '≋';return '☁'}
const AQI_CLASSES=['aqi-good','aqi-fair','aqi-lightly','aqi-moderately','aqi-heavily','aqi-severely'];
function createWeatherRow(city){
 const row=document.createElement('li');row.className='weather-row';row.dataset.city=city;
 const cityBlock=document.createElement('div');cityBlock.className='weather-city-block';
 const left=document.createElement('div');left.className='weather-city-wrap';
 const name=document.createElement('strong');name.className='weather-city-name';name.textContent=city;
 left.append(name);
 if(!DEFAULT_CITIES.includes(city)){
  const removeBtn=document.createElement('button');removeBtn.type='button';removeBtn.className='weather-remove';removeBtn.textContent='×';removeBtn.setAttribute('aria-label',`从列表移除${city}`);
  removeBtn.addEventListener('click',()=>{const currentName=row.dataset.city||city;const idx=weatherCities.indexOf(currentName);if(idx!==-1){weatherCities.splice(idx,1);saveWeatherCities()}row.remove();document.querySelector('#weather-status').textContent=`已移除${currentName}。`});
  left.append(removeBtn);
 }
 const aqi=document.createElement('span');aqi.className='weather-aqi';
 cityBlock.append(left,aqi);
 const details=document.createElement('div');details.className='weather-details';
 const icon=document.createElement('span');icon.className='weather-condition-icon';icon.setAttribute('aria-hidden','true');icon.textContent='·';
 const condGroup=document.createElement('div');condGroup.className='weather-condition-group';
 const condition=document.createElement('span');condition.className='weather-condition';condition.textContent='加载中';
 const range=document.createElement('span');range.className='weather-range';
 condGroup.append(condition,range);
 const temp=document.createElement('span');temp.className='weather-temperature';temp.textContent='—';
 details.append(icon,condGroup,temp);row.append(cityBlock,details);
 return {row,name,aqi,icon,condition,range,temp};
}
function applyWeatherData(data,elements){
 if(data.city){elements.name.textContent=data.city;elements.row.dataset.city=data.city}
 const description=data.today?.condition||'暂无天气';
 elements.icon.textContent=weatherIcon(description);
 elements.condition.textContent=description;
 const low=data.today?.low,high=data.today?.high;
 elements.range.textContent=(low!=null&&high!=null&&low!==''&&high!=='')?`${Math.round(Number(low))}°~${Math.round(Number(high))}°`:'';
 elements.temp.textContent=data.now?.temperature==null?'—':`${Math.round(Number(data.now.temperature))}°`;
 elements.aqi.classList.remove(...AQI_CLASSES);
 const aq=data.air_quality;
 if(aq&&aq.aqi!=null){
  const label=aq.level?.includes('污染')?aq.level:`空气${aq.level||''}`;
  elements.aqi.textContent=`${label} · AQI ${aq.aqi}`;
  if(aq.category&&AQI_CLASSES.includes(`aqi-${aq.category}`))elements.aqi.classList.add(`aqi-${aq.category}`);
  if(aq.pm2_5!=null)elements.aqi.title=`PM2.5 ${aq.pm2_5} μg/m³`;
 }else{
  elements.aqi.textContent='';
  elements.aqi.removeAttribute('title');
 }
}
function applyWeatherError(elements){
 elements.icon.textContent='·';elements.condition.textContent='暂不可用';elements.range.textContent='';elements.temp.textContent='—';
 elements.aqi.classList.remove(...AQI_CLASSES);elements.aqi.textContent='';
}
async function fetchWeather(query,elements){
 try{
  const response=await fetch(`/api/v1/weather?city=${encodeURIComponent(query)}`);
  const body=await response.json();
  if(!response.ok)throw Object.assign(new Error(body.message||'天气暂不可用'),{status:response.status});
  applyWeatherData(body.data,elements);
  return body.data;
 }catch(error){
  applyWeatherError(elements);
  throw error;
 }
}
async function loadWeatherList(){
 const request=++weatherRequest,list=document.querySelector('#weather-list'),status=document.querySelector('#weather-status'),refresh=document.querySelector('#weather-refresh');
 list.replaceChildren();refresh.disabled=true;status.textContent='正在更新天气…';
 const snapshot=[...weatherCities];
 const rowMap=snapshot.map(city=>{const elements=createWeatherRow(city);list.append(elements.row);return {city,elements}});
 let failed=0;
 try{
  const res=await fetch(`/api/v1/weather/batch?cities=${encodeURIComponent(snapshot.join(','))}`);
  if(res.status===404){
   const results=await Promise.allSettled(rowMap.map(({city,elements})=>fetchWeather(city,elements)));
   failed=results.filter(r=>r.status==='rejected').length;
  }else{
   const body=await res.json();
   if(!res.ok||!Array.isArray(body?.data?.items))throw Error();
   if(request!==weatherRequest)return;
   body.data.items.forEach((item,idx)=>{
    const target=rowMap[idx];
    if(!target)return;
    if(item?.ok&&item.data)applyWeatherData(item.data,target.elements);
    else{failed++;applyWeatherError(target.elements)}
   });
  }
 }catch{
  failed=rowMap.length;
  rowMap.forEach(({elements})=>applyWeatherError(elements));
 }
 if(request!==weatherRequest)return;
 refresh.disabled=false;
 status.textContent=failed?`${failed} 个城市暂时无法获取，点击右上角重试。`:'天气数据已更新';
}
document.querySelector('#weather-refresh').addEventListener('click',loadWeatherList);
document.querySelector('#city-form').addEventListener('submit',async e=>{
 e.preventDefault();
 const form=e.currentTarget,input=document.querySelector('#city-input'),submitBtn=form.querySelector('button'),raw=input.value.trim(),targetCity=extractCityName(raw);
 if(!raw||!/[\u3400-\u9fffA-Za-z]/.test(targetCity)||!/^[\u3400-\u9fffA-Za-z\s,，/\-]{1,30}$/.test(raw)){showCityError('请输入有效的城市名称，例如成都、桂林或大连。');return}
 if(weatherCities.includes(targetCity)){document.querySelector('#weather-status').textContent=`${targetCity}已在列表中。`;return}
 const list=document.querySelector('#weather-list'),elements=createWeatherRow(targetCity);
 list.prepend(elements.row);submitBtn.disabled=true;
 try{
  const data=await fetchWeather(raw,elements);
  const finalCity=(data?.city||targetCity).trim();
  if(weatherCities.includes(finalCity)){elements.row.remove();input.value='';document.querySelector('#weather-status').textContent=`${finalCity}已在列表中。`;return}
  weatherCities.unshift(finalCity);saveWeatherCities();
  if(!elements.row.isConnected&&![...list.children].some(li=>li.dataset.city===finalCity))list.prepend(elements.row);
  input.value='';document.querySelector('#weather-status').textContent=`已添加并显示${finalCity}的天气。`;
 }catch(error){
  elements.row.remove();
  if([400,404,422].includes(error.status))showCityError(error.message||'没有找到该城市，请检查名称后重试。');
  else document.querySelector('#weather-status').textContent='查询失败，请稍后重试。';
 }finally{submitBtn.disabled=false}
});
loadWeatherList();

async function loadNews(forceRefresh=false){
 const list=document.querySelector('#news-list'),button=document.querySelector('#refresh-news');
 button.disabled=true;list.classList.remove('news-results');list.replaceChildren();
 const status=document.createElement('p');status.setAttribute('role','status');status.textContent='正在获取最新资讯…';list.append(status);
 try{
  const res=await fetch(forceRefresh?'/api/v1/news?refresh=true':'/api/v1/news');if(!res.ok)throw Error();const {data}=await res.json();
  if(!Array.isArray(data)||!data.length){status.textContent='暂时没有新闻，请稍后再试。';document.querySelector('#brief-news').textContent='暂无热点';return}
  document.querySelector('#brief-news').textContent=data[0].title||'今日热点';
  document.querySelector('#brief-news-sub').textContent=`共 ${data.length} 条实时热搜 · 点击查看`;
  list.replaceChildren();list.classList.add('news-results');
  for(const item of data){
   const row=document.createElement('article');row.className='news-item';
   const title=document.createElement('button');title.type='button';title.className='news-title';title.textContent=item.title||'无标题';
   title.addEventListener('click',()=>openNewsDetail(item));
   const meta=document.createElement('p');let when='时间未知';
   if(item.fetched_at){const date=new Date(item.fetched_at);if(!isNaN(date))when=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}).format(date)}
   meta.textContent=`${item.source||'百度热搜'} · ${when} 更新`;
   row.append(title,meta);list.append(row);
  }
 }catch{
  status.textContent='暂时无法获取新闻，请检查网络后重试。';
  document.querySelector('#brief-news').textContent='热点暂不可用';
 }finally{button.disabled=false}
}
document.querySelector('#refresh-news').addEventListener('click',()=>loadNews(true));
loadNews(false);

function openNewsDetail(item){
 document.querySelector('#detail-title').textContent=item.title||'无标题';
 const date=item.fetched_at?new Date(item.fetched_at):null;
 const updated=date&&!isNaN(date)?new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'long',day:'numeric',hour:'2-digit',minute:'2-digit'}).format(date)+' 更新':'更新时间未知';
 document.querySelector('#detail-meta').textContent=`${item.source||'百度热搜'} · ${updated}`;
 document.querySelector('#detail-summary').textContent=item.summary?.trim()||'该热点暂未提供摘要，可通过下方链接查看更多相关报道。';
 const link=document.querySelector('#detail-link');link.removeAttribute('href');
 try{const url=new URL(item.url);if(url.protocol==='https:'&&['m.baidu.com','www.baidu.com','www.toutiao.com','m.toutiao.com'].includes(url.hostname))link.href=url.href}catch{}
 link.hidden=!link.hasAttribute('href');location.hash='news-detail';
}
document.querySelector('#back-news').addEventListener('click',()=>{location.hash='news'});

async function loadCalendar(){
 const name=document.querySelector('#holiday-name'),subtitle=document.querySelector('#holiday-subtitle'),count=document.querySelector('#holiday-count'),unit=document.querySelector('#holiday-unit'),status=document.querySelector('#calendar-status');
 const briefHoliday=document.querySelector('#brief-holiday'),briefSub=document.querySelector('#brief-holiday-sub');
 try{
  const res=await fetch('/api/v1/calendar/today');if(!res.ok)throw Error();const {data}=await res.json();const h=data.next_holiday;
  if(h){
   name.textContent=h.name;
   subtitle.textContent=h.end_date?`${h.date} 至 ${h.end_date}`:`${h.date} · 法定节日`;
   count.textContent=h.in_progress?'假期中':String(h.days_left);
   unit.textContent=h.in_progress?'':'天后';
   status.textContent=h.end_date?`来源：${h.source}`:'具体放假与调休安排以官方通知为准。';
   briefHoliday.textContent=h.in_progress?`${h.name} · 假期中`:`距${h.name} ${h.days_left} 天`;
   briefSub.textContent=`${data.day_type||'今日'} · ${h.date} 起`;
  }else{
   name.textContent='暂无已核实的节日';subtitle.textContent='请以官方通知为准';count.textContent='—';unit.textContent='';status.textContent='后续年份的假期安排尚未收录。';
   briefHoliday.textContent=data.day_type||'北京时间';briefSub.textContent=data.date||'查看日历安排';
  }
 }catch{
  name.textContent='暂时无法获取节日信息';subtitle.textContent='请稍后重试';count.textContent='—';unit.textContent='';status.textContent='当前按北京时间显示日期。';
  briefHoliday.textContent=part('weekday')||'今日日历';
 }
}
loadCalendar();

/* 任务清单：本机设备空间隔离 + 账号跨端登录同步 */
const TASK_SPACE_KEY='morning_task_space_v1';
const TASK_AUTH_KEY='morning_task_auth_v1';
function getTaskSpaceId(){
 let id=safeGet(TASK_SPACE_KEY);
 if(!id||id.length<12){
  id=(typeof crypto!=='undefined'&&crypto.randomUUID)?crypto.randomUUID():Array.from({length:32},()=>Math.floor(Math.random()*16).toString(16)).join('');
  safeSet(TASK_SPACE_KEY,id);
 }
 return id;
}
function getTaskAuth(){
 try{const parsed=JSON.parse(safeGet(TASK_AUTH_KEY)||'null');if(parsed?.username&&parsed?.token)return parsed}catch{}
 return null;
}
function setTaskAuth(auth){if(auth)safeSet(TASK_AUTH_KEY,JSON.stringify(auth));else safeRemove(TASK_AUTH_KEY);syncAuthUI()}
function syncAuthUI(){
 const auth=getTaskAuth(),chip=document.querySelector('#auth-trigger'),guestPane=document.querySelector('#auth-guest-pane'),userPane=document.querySelector('#auth-user-pane'),userLabel=document.querySelector('#auth-current-user');
 if(auth){
  chip.textContent=`👤 ${auth.username}`;chip.classList.add('is-logged-in');
  guestPane.hidden=true;userPane.hidden=false;userLabel.textContent=auth.username;
 }else{
  chip.textContent='本机空间 · 登录同步';chip.classList.remove('is-logged-in');
  guestPane.hidden=false;userPane.hidden=true;
 }
}
syncAuthUI();

const dayBase=new Date(Date.UTC(Number(part('year')),Number(part('month'))-1,Number(part('day'))));
let weekOffset=0,dayRequest=0;const holidayCache=new Map();
const dayIso=d=>`${d.getUTCFullYear()}-${String(d.getUTCMonth()+1).padStart(2,'0')}-${String(d.getUTCDate()).padStart(2,'0')}`;
const todayIso=dayIso(dayBase);
let selectedTaskDate=todayIso,taskRequest=0;

async function taskFetch(url,options={}){
 const auth=getTaskAuth(),headers={'X-Task-Space':getTaskSpaceId(),...(options.headers||{})};
 if(auth?.token)headers['Authorization']=`Bearer ${auth.token}`;
 const res=await fetch(url,{...options,headers});
 let body;try{body=await res.json()}catch{throw Error('服务器返回异常')}
 if(res.status===401&&auth){setTaskAuth(null);throw Error('登录状态已过期，已切回本机空间，请重新登录')}
 if(!res.ok)throw Error(body.message||'操作失败');
 return body.data;
}

function updateTaskBriefing(items){
 const done=items.filter(i=>i.completed).length,total=items.length;
 document.querySelector('#brief-tasks').textContent=total?`已完成 ${done} / ${total}`:'今日暂无待办';
 const pending=items.find(i=>!i.completed);
 document.querySelector('#brief-tasks-sub').textContent=pending?`下一项：${pending.title}`:(total?'今日计划已全部完成 🎉':'点击添加今日小目标');
}

async function loadTasks(){
 const selected=selectedTaskDate,requestId=++taskRequest,list=document.querySelector('#task-list'),status=document.querySelector('#task-status');
 list.replaceChildren();document.querySelector('#task-completed').textContent='—';document.querySelector('#task-total').textContent='/ —';status.textContent='正在加载…';
 try{
  const items=await taskFetch(`/api/v1/tasks?day=${encodeURIComponent(selected)}`);
  if(requestId!==taskRequest)return;
  const doneCount=items.filter(item=>item.completed).length;
  document.querySelector('#task-completed').textContent=doneCount;
  document.querySelector('#task-total').textContent=`/ ${items.length}`;
  document.querySelector('#task-progress').style.setProperty('--progress',`${items.length?doneCount/items.length*100:0}%`);
  if(selected===todayIso)updateTaskBriefing(items);
  status.textContent=items.length?'':'清单还是空的，先写下你的第一个小目标。';
  for(const item of items){
   const li=document.createElement('li');li.className='task-item';
   const check=document.createElement('input');check.type='checkbox';check.checked=item.completed;check.setAttribute('aria-label',`标记${item.title}为${item.completed?'未完成':'已完成'}`);
   const text=document.createElement('span');text.textContent=item.title;if(item.completed)text.className='done';
   const remove=document.createElement('button');remove.type='button';remove.textContent='删除';remove.setAttribute('aria-label',`删除任务：${item.title}`);
   check.addEventListener('change',async()=>{check.disabled=true;try{await taskFetch(`/api/v1/tasks/${item.id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({completed:check.checked})});if(selected===selectedTaskDate)loadTasks()}catch(error){check.checked=!check.checked;status.textContent=error.message;check.disabled=false}});
   remove.addEventListener('click',async()=>{remove.disabled=true;try{await taskFetch(`/api/v1/tasks/${item.id}`,{method:'DELETE'});if(selected===selectedTaskDate)loadTasks()}catch(error){status.textContent=error.message;remove.disabled=false}});
   li.append(check,text,remove);list.append(li);
  }
 }catch(error){if(requestId===taskRequest)status.textContent=error.message||'任务加载失败，请稍后重试。'}
}

document.querySelector('#task-form').addEventListener('submit',async e=>{
 e.preventDefault();
 const input=document.querySelector('#task-input'),button=e.currentTarget.querySelector('button'),status=document.querySelector('#task-status'),title=input.value.trim(),selected=selectedTaskDate;
 if(!title){status.textContent='请输入任务内容。';return}
 button.disabled=true;
 try{
  await taskFetch('/api/v1/tasks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({date:selected,title})});
  input.value='';
  if(selected===selectedTaskDate)await loadTasks();
  else status.textContent=`任务已添加到 ${selected}。`;
 }catch(error){status.textContent=error.message}finally{button.disabled=false}
});

/* 账号弹窗事件 */
const authDialog=document.querySelector('#auth-dialog'),authError=document.querySelector('#auth-error');
document.querySelector('#auth-trigger').addEventListener('click',()=>{authError.textContent='';syncAuthUI();if(!authDialog.open)authDialog.showModal()});
document.querySelector('#auth-cancel-btn').addEventListener('click',()=>authDialog.close());
document.querySelector('#auth-close-btn').addEventListener('click',()=>authDialog.close());
document.querySelector('#auth-logout-btn').addEventListener('click',()=>{setTaskAuth(null);authDialog.close();loadTasks()});

async function submitAuth(mode){
 const username=document.querySelector('#auth-username').value.trim(),password=document.querySelector('#auth-password').value;
 const claim=document.querySelector('#auth-claim-box').checked?getTaskSpaceId():null;
 if(username.length<2){authError.textContent='用户名至少需要 2 个字符。';return}
 if(password.length<6){authError.textContent='密码至少需要 6 位。';return}
 authError.textContent='';
 const loginBtn=document.querySelector('#auth-login-btn'),regBtn=document.querySelector('#auth-register-btn');
 loginBtn.disabled=regBtn.disabled=true;
 try{
  const endpoint=mode==='register'?'/api/v1/tasks/auth/register':'/api/v1/tasks/auth/login';
  const res=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password,claim_space:claim})});
  const body=await res.json();
  if(!res.ok)throw Error(body.message||'认证失败，请检查输入');
  setTaskAuth({username:body.data.username,token:body.data.token});
  document.querySelector('#auth-password').value='';
  authDialog.close();
  await loadTasks();
 }catch(error){authError.textContent=error.message||'请求失败，请稍后重试'}finally{loginBtn.disabled=regBtn.disabled=false}
}
document.querySelector('#auth-form').addEventListener('submit',e=>{e.preventDefault();submitAuth('login')});
document.querySelector('#auth-register-btn').addEventListener('click',()=>submitAuth('register'));

async function chooseDate(date,button){
 const selected=document.querySelector('#selected-date');document.querySelectorAll('.day-strip button').forEach(el=>{el.classList.remove('selected');el.setAttribute('aria-pressed','false')});button.classList.add('selected');button.setAttribute('aria-pressed','true');
 const token=++dayRequest,key=dayIso(date),year=date.getUTCFullYear();selectedTaskDate=key;document.querySelector('#task-date-label').textContent=key===todayIso?'今天':`${date.getUTCMonth()+1}月${date.getUTCDate()}日`;loadTasks();selected.replaceChildren();const label=document.createElement('span'),text=document.createElement('strong');label.textContent=key===todayIso?'今天':`${date.getUTCMonth()+1}月${date.getUTCDate()}日`;text.textContent='正在查看这一天…';selected.append(label,text);
 try{let payload=holidayCache.get(year);if(!payload){const res=await fetch(`/api/v1/calendar/holidays?year=${year}`);if(!res.ok)throw Error();payload=(await res.json()).data;holidayCache.set(year,payload)}if(token!==dayRequest)return;const item=(payload.holidays||[]).find(h=>h.day===key);text.textContent=item?`${item.name||''} · ${item.day_type}`:payload.covered_years?.includes(year)?'这一天没有特殊放假或调休记录。':'这一天的假期安排尚未收录。';}catch{if(token===dayRequest)text.textContent='暂时无法获取假期信息，请稍后再试。'}
}
function renderDays(){const strip=document.querySelector('#day-strip');strip.replaceChildren();const labels=['日','一','二','三','四','五','六'];const first=new Date(Date.UTC(dayBase.getUTCFullYear(),dayBase.getUTCMonth()+weekOffset,1));const total=new Date(Date.UTC(first.getUTCFullYear(),first.getUTCMonth()+1,0)).getUTCDate();const title=document.querySelector('.day-strip-head h2');if(title)title.textContent=`${first.getUTCFullYear()}年${first.getUTCMonth()+1}月`;labels.forEach(l=>{const h=document.createElement('em');h.className='day-weekhead';h.textContent=l;strip.append(h)});for(let k=0;k<first.getUTCDay();k++){const gap=document.createElement('i');gap.className='day-gap';gap.setAttribute('aria-hidden','true');strip.append(gap)}let initial=null;for(let i=1;i<=total;i++){const date=new Date(Date.UTC(first.getUTCFullYear(),first.getUTCMonth(),i));const button=document.createElement('button');button.type='button';const week=document.createElement('span'),num=document.createElement('strong');const isToday=dayIso(date)===todayIso;week.textContent=isToday?'今天':`周${labels[date.getUTCDay()]}`;num.textContent=String(i);button.setAttribute('aria-label',`${date.getUTCMonth()+1}月${i}日 ${week.textContent}`);button.setAttribute('aria-pressed','false');button.append(week,num);button.addEventListener('click',()=>chooseDate(date,button));strip.append(button);if(isToday||(initial===null&&i===1))initial=[date,button]}if(initial)chooseDate(initial[0],initial[1])}
document.querySelector('#prev-week').addEventListener('click',()=>{weekOffset--;renderDays()});document.querySelector('#next-week').addEventListener('click',()=>{weekOffset++;renderDays()});renderDays();
