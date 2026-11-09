/* 地点主题图片：服务端管理密钥，失败时展示本站备用插画。 */
(() => {
  const art = document.querySelector('#picture-art'), title = document.querySelector('#picture-status');
  const author = document.querySelector('#picture-author'), source = document.querySelector('#picture-source');
  const description = document.querySelector('#picture-description'), notice = document.querySelector('#picture-notice');
  const button = document.querySelector('#next-picture');
  let current = '', busy = false;
  const referral = 'utm_source=morning_glory_gazette&utm_medium=referral';
  function trustedUrl(value, hosts) {
    try { const url = new URL(value, location.origin); return url.protocol === 'https:' && hosts.includes(url.hostname) ? url : null; } catch { return null; }
  }
  function makeLink(label, url) { const a = document.createElement('a'); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = label; return a; }
  function setAttribution(item) {
    author.replaceChildren(); source.replaceChildren();
    if (item.provider === 'Unsplash') {
      const profile = trustedUrl(item.author_url, ['unsplash.com','www.unsplash.com']);
      if (profile) { profile.search += (profile.search ? '&' : '') + referral; author.append('摄影：', makeLink(item.author, profile.href)); }
      const link = new URL('https://unsplash.com/'); link.search = referral;
      source.append('图片来自 ', makeLink('Unsplash', link.href));
      const photo = trustedUrl(item.source_url, ['unsplash.com','www.unsplash.com']);
      if (photo) { photo.search += (photo.search ? '&' : '') + referral; source.append(' · ', makeLink('查看照片', photo.href)); }
    } else {
      author.textContent = item.author ? `作者：${item.author}` : '';
      const link = trustedUrl(item.source_url, ['gitee.com']);
      if (link) source.append(makeLink('查看来源', link.href));
    }
  }
  async function json(url) { const controller = new AbortController(); const timer = setTimeout(() => controller.abort(), 8500); try { const r = await fetch(url, {signal:controller.signal}); const data = await r.json(); if (!r.ok) throw Error(data.message || '图片暂时无法获取'); return data.data; } finally { clearTimeout(timer); } }
  function show(item, message='') {
    return new Promise((resolve, reject) => {
      const image = new Image(); image.className = 'picture-photo'; image.decoding = 'async'; image.alt = item.provider === 'Unsplash' ? `${item.title}主题照片，实际拍摄地请查看来源` : (item.title || '备用插画');
      image.onload = () => { art.replaceChildren(image); art.classList.add('has-image'); title.textContent = item.title || '每日图片'; description.textContent = item.description || ''; notice.textContent = message || item.notice || ''; setAttribution(item); current = item.image_url; resolve(); };
      image.onerror = () => reject(Error('图片加载失败')); image.src = item.image_url;
    });
  }
  async function load(isRandom = false) {
    if (busy) return; busy = true; button.disabled = true; notice.textContent = '正在加载地点照片…';
    try { const suffix = isRandom && current ? `?exclude=${encodeURIComponent(current)}` : ''; const data = await json(`/api/v1/image/destination${suffix}`); await show(data); }
    catch (error) {
      if (!current) {
        try { const fallback = await json('/api/v1/image/today'); await show(fallback, `${error.message || '地点照片暂不可用'}；当前显示项目插画。`); }
        catch { title.textContent = '暂时无法加载图片'; notice.textContent = '请稍后重试。'; }
      } else { notice.textContent = `${error.message || '地点照片暂不可用'}，当前保留原图。`; }
    } finally { busy = false; button.disabled = false; }
  }
  button.addEventListener('click', () => load(true));
  load();
})();
