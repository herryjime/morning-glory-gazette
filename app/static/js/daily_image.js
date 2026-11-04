/* 成员五：每日图片卡片
 * 接口：GET /api/v1/image/today、GET /api/v1/image/random?exclude=<当前图片地址>
 * 元素 ID 与组长对齐：画面容器 #picture-art、标题 #picture-status、
 * 作者 #picture-author、来源 #picture-source、按钮 #next-picture。
 * 状态：容器上的 is-loading / is-empty / is-error 控制备用画面。
 */
(function () {
  'use strict';

  const MAX_HINT_FAILURES = 3;   // 连续换图失败次数上限，超过后展示错误说明
  const REQUEST_TIMEOUT = 8000;  // 请求超时（毫秒）

  const art = document.getElementById('picture-art');
  const button = document.getElementById('next-picture');
  const titleEl = document.getElementById('picture-status');
  const authorEl = document.getElementById('picture-author');
  const sourceEl = document.getElementById('picture-source');
  if (!art || !button || !titleEl) return;  // 卡片未就绪时不报错，不影响其他卡片

  const state = {
    imageUrl: null,   // 当前显示的图片地址，作为 random 的 exclude 参数
    failures: 0,      // 连续请求失败次数
    busy: false,      // 防止连点造成并发请求
    hasImage: false,  // 是否已成功显示过真实图片
    token: 0,         // 请求序号，用于丢弃过期响应
  };

  function setStatus(name) {
    art.classList.remove('is-loading', 'is-empty', 'is-error');
    if (name) art.classList.add(name);
  }

  /* -------- 只接受可信的图片地址，拒绝 javascript:/data: 等协议 -------- */
  function safeImageUrl(value) {
    if (typeof value !== 'string' || !value) return null;
    try {
      const url = new URL(value, location.origin);
      return ['http:', 'https:'].includes(url.protocol) && url.pathname ? url.href : null;
    } catch (_) { return null; }
  }

  /* -------- 来源链接只允许 http/https，且必须带主机名 -------- */
  function safeSourceUrl(value) {
    if (typeof value !== 'string' || !value) return null;
    try {
      const url = new URL(value);
      return ['http:', 'https:'].includes(url.protocol) && url.hostname ? url.href : null;
    } catch (_) { return null; }
  }

  /* -------- 带超时的 fetch，统一取出 data 字段 -------- */
  async function request(url) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT);
    try {
      const response = await fetch(url, { signal: controller.signal, headers: { Accept: 'application/json' } });
      let body = null;
      try { body = await response.json(); } catch (_) { body = null; }
      if (!response.ok) {
        const message = body && typeof body.message === 'string' ? body.message : '请求失败';
        throw new Error(message);
      }
      if (!body || typeof body !== 'object') throw new Error('返回数据格式不正确');
      return body.data || null;
    } finally {
      clearTimeout(timer);
    }
  }

  /* -------- 元信息：标题、作者、来源，全部用 textContent 写入 -------- */
  function renderMeta(title, author, sourceUrl) {
    titleEl.textContent = title;
    authorEl.textContent = author ? `作者：${author}` : '作者未提供';
    sourceEl.replaceChildren();
    const link = safeSourceUrl(sourceUrl);
    if (link) {
      const a = document.createElement('a');
      a.href = link;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = '查看来源 ↗';
      sourceEl.append(a);
    } else {
      sourceEl.textContent = '来源未提供';
    }
    sourceEl.hidden = false;
  }

  /* -------- 备用画面：文字说明，绝不出现破图 -------- */
  function showFallback(head, detail, kind) {
    art.replaceChildren();
    art.classList.remove('has-image');
    setStatus(kind || 'is-empty');
    titleEl.textContent = head;
    authorEl.textContent = '';
    sourceEl.replaceChildren();
    sourceEl.textContent = detail;
    sourceEl.hidden = false;
  }

  /* -------- 渲染图片：等 onload 完成再替换，避免闪白 -------- */
  function render(item) {
    const src = safeImageUrl(item && item.image_url);
    if (!src) { showFallback('今天还没有图片', '稍后再来看看吧。'); return; }

    const title = typeof item.title === 'string' && item.title.trim() ? item.title.trim() : '晨光一景';
    const author = typeof item.author === 'string' && item.author.trim() ? item.author.trim() : null;

    const token = state.token;
    const img = new Image();
    img.decoding = 'async';
    img.className = 'picture-photo';
    // 有意义的 alt：描述画面并补充作者，方便读屏与图片加载失败时的提示。
    img.alt = author ? `${title}（图片作者：${author}）` : title;

    img.addEventListener('load', () => {
      if (state.token !== token) return;  // 已有更新的请求，丢弃旧结果
      art.replaceChildren(img);
      art.classList.add('has-image');
      setStatus(null);
      renderMeta(title, author, item.source_url);
      state.imageUrl = src;
      state.hasImage = true;
      state.failures = 0;
    }, { once: true });

    img.addEventListener('error', () => {
      if (state.token !== token) return;
      state.hasImage = false;
      state.imageUrl = null;
      showFallback('图片加载失败', '地址可能已失效，换一张试试。', 'is-error');
    }, { once: true });

    img.src = src;
  }

  /* -------- 主流程：random 为 true 时走“换一张” -------- */
  async function load(random) {
    if (state.busy) return;
    state.busy = true;
    button.disabled = true;
    const token = ++state.token;

    if (!state.hasImage) {
      setStatus('is-loading');
      titleEl.textContent = random ? '正在换一张…' : '正在加载今日图片…';
    }

    const query = random && state.imageUrl ? `?exclude=${encodeURIComponent(state.imageUrl)}` : '';
    const url = random ? `/api/v1/image/random${query}` : '/api/v1/image/today';

    try {
      const data = await request(url);
      if (state.token !== token) return;
      if (!data) { showFallback('今天还没有图片', '稍后再来看看吧。'); return; }
      render(data);
    } catch (error) {
      if (state.token !== token) return;
      state.failures += 1;
      const timeout = error && error.name === 'AbortError';
      // 已显示图片时保留原图，只在连续失败过多时改为错误说明，不打断阅读。
      if (state.hasImage && state.failures < MAX_HINT_FAILURES && !timeout) {
        sourceEl.textContent = '换图失败，当前显示上一张图片。';
        sourceEl.hidden = false;
      } else {
        showFallback(
          '暂时无法获取图片',
          timeout ? '请求超时，请稍后重试。' : ((error && error.message) || '请检查网络后重试。'),
          'is-error'
        );
      }
    } finally {
      if (state.token === token) {
        state.busy = false;
        button.disabled = false;
      }
    }
  }

  button.addEventListener('click', () => load(true));

  // 从其他页面切回图片页，且此前没加载成功（例如初始网络抖动），再试一次。
  window.addEventListener('hashchange', () => {
    if (location.hash.slice(1) === 'picture' && !state.hasImage && !state.busy) load(false);
  });

  // 手机从后台切回前台时补一次今日图片，同一天内容不变，不额外消耗。
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && !state.hasImage && !state.busy) load(false);
  });

  load(false);
})();
