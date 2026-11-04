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
document.querySelector('#next-picture').addEventListener('click',()=>{const active=document.querySelector('#picture-art').classList.toggle('evening');document.querySelector('#picture-status').textContent=active?'暮色风景':'晨间风景'});
document.querySelector('#city-form').addEventListener('submit',async e=>{e.preventDefault();const city=document.querySelector('#city-input').value.trim(),status=document.querySelector('#weather-status');if(!city){status.textContent='请输入城市名称。';return}status.textContent='正在查询天气…';try{const res=await fetch(`/api/v1/weather?city=${encodeURIComponent(city)}`);if(!res.ok)throw Error();const {data}=await res.json();document.querySelector('#weather-city').textContent=data.city||city;document.querySelector('#temperature').textContent=data.temperature==null?'—':`${data.temperature}°`;document.querySelector('#weather-description').textContent=data.condition||'暂无天气状况';status.textContent='天气已更新。'}catch{status.textContent='天气服务暂时不可用，请稍后再试。'}});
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
