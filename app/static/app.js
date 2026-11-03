const list = document.querySelector('#items');
const message = document.querySelector('#message');
async function request(url, options) {
  const response = await fetch(url, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.message || '请求失败');
  return result.data;
}
async function load() {
  try {
    const items = await request('/api/v1/items');
    list.replaceChildren();
    if (!items.length) { const li = document.createElement('li'); li.textContent = '还没有记录，添加第一条吧。'; list.append(li); }
    for (const item of items) {
      const li = document.createElement('li'); const text = document.createElement('span'); text.textContent = item.title;
      const button = document.createElement('button'); button.textContent = '删除'; button.onclick = async () => { try { await request(`/api/v1/items/${item.id}`, {method:'DELETE'}); message.textContent = ''; await load(); } catch (error) { message.textContent = error.message; } };
      li.append(text, button); list.append(li);
    }
  } catch (error) { message.textContent = `加载失败：${error.message}`; }
}
document.querySelector('#form').addEventListener('submit', async event => {
  event.preventDefault(); const input = document.querySelector('#title');
  try { await request('/api/v1/items', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:input.value})}); input.value=''; message.textContent='添加成功'; await load(); } catch(error) { message.textContent=error.message; }
});
load();
