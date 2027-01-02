"""Embedded mobile-first HTML5 web UI for phone song ordering and remote control."""

MOBILE_HTML = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
<title>Karapaoke 手機點歌遙控器</title>
<style>
  :root {
    --bg: #0b1020;
    --card: #151e38;
    --card2: #1c284a;
    --border: rgba(148, 163, 184, 0.2);
    --text: #f1f5f9;
    --muted: #94a3b8;
    --cyan: #38bdf8;
    --emerald: #34d399;
    --amber: #fbbf24;
    --rose: #fb7185;
    --violet: #a78bfa;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft JhengHei", sans-serif;
    padding-bottom: 24px;
  }
  header {
    position: sticky;
    top: 0;
    z-index: 20;
    background: rgba(11, 16, 32, 0.94);
    backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border);
    padding: 12px 14px 10px;
  }
  .top-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
  }
  .brand { font-weight: 700; font-size: 16px; }
  .badge {
    font-size: 11px;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.16);
    color: var(--cyan);
    border: 1px solid rgba(56, 189, 248, 0.35);
  }
  .badge.song { background: rgba(52, 211, 153, 0.16); color: var(--emerald); border-color: rgba(52, 211, 153, 0.4); }
  .badge.gap { background: rgba(251, 191, 36, 0.16); color: var(--amber); border-color: rgba(251, 191, 36, 0.4); }

  .now-playing {
    font-size: 13.5px;
    font-weight: 600;
    color: #e2e8f0;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    margin-bottom: 10px;
  }
  .ctrl-row {
    display: grid;
    grid-template-columns: 1fr 1.15fr 0.85fr;
    gap: 8px;
    margin-bottom: 8px;
  }
  button {
    font-family: inherit;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--card2);
    color: var(--text);
    font-weight: 600;
    font-size: 13.5px;
    padding: 10px 8px;
    cursor: pointer;
    transition: transform 0.08s ease, opacity 0.15s ease;
  }
  button:active { transform: scale(0.96); opacity: 0.85; }
  .btn-cut {
    background: rgba(251, 113, 133, 0.18);
    border-color: rgba(251, 113, 133, 0.5);
    color: #fecdd3;
  }
  .btn-primary {
    background: rgba(56, 189, 248, 0.22);
    border-color: rgba(56, 189, 248, 0.55);
    color: #e0f2fe;
  }
  .btn-top {
    background: rgba(251, 191, 36, 0.18);
    border-color: rgba(251, 191, 36, 0.5);
    color: #fef3c7;
  }
  .btn-sm {
    padding: 7px 10px;
    font-size: 12.5px;
    border-radius: 8px;
  }
  .vol-row {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 12px;
    color: var(--muted);
  }
  .vol-row input[type=range] {
    flex: 1;
    accent-color: var(--cyan);
    height: 22px;
  }

  .container { padding: 12px 14px; max-width: 680px; margin: 0 auto; }

  .search-box {
    display: flex;
    gap: 8px;
    margin-bottom: 12px;
  }
  .search-box input {
    flex: 1;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    color: var(--text);
    padding: 11px 12px;
    font-size: 14px;
    outline: none;
  }
  .search-box input:focus { border-color: var(--cyan); }

  .tabs {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 6px;
    margin-bottom: 12px;
  }
  .tab {
    background: var(--card);
    padding: 9px 4px;
    font-size: 12.5px;
    color: var(--muted);
  }
  .tab.active {
    background: rgba(56, 189, 248, 0.18);
    border-color: var(--cyan);
    color: #fff;
  }

  .list { display: flex; flex-direction: column; gap: 8px; }
  .item {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 11px 12px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .item-title { font-size: 14px; font-weight: 600; line-height: 1.35; word-break: break-word; }
  .item-meta { font-size: 11.5px; color: var(--muted); }
  .item-actions { display: flex; gap: 6px; flex-wrap: wrap; }
  .empty { text-align: center; color: var(--muted); padding: 28px 12px; font-size: 13.5px; }

  .toast {
    position: fixed;
    bottom: 18px;
    left: 50%;
    transform: translateX(-50%);
    background: rgba(15, 23, 42, 0.95);
    border: 1px solid var(--cyan);
    color: #fff;
    padding: 9px 16px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    z-index: 99;
    display: none;
    max-width: 90vw;
    text-align: center;
  }
  .btn-done {
    background: rgba(52, 211, 153, 0.24) !important;
    border-color: var(--emerald) !important;
    color: #d1fae5 !important;
  }
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(2, 6, 23, 0.62);
    backdrop-filter: blur(4px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 120;
    padding: 20px;
  }
  .modal-backdrop.open { display: flex; }
  .modal-card {
    background: #131c36;
    border: 1.5px solid var(--emerald);
    border-radius: 18px;
    padding: 22px 20px 18px;
    width: 100%;
    max-width: 320px;
    text-align: center;
    box-shadow: 0 18px 48px rgba(0, 0, 0, 0.55);
    animation: popIn 0.16s ease-out;
  }
  @keyframes popIn {
    from { opacity: 0; transform: scale(0.9); }
    to { opacity: 1; transform: scale(1); }
  }
  .modal-icon { font-size: 38px; line-height: 1; margin-bottom: 8px; }
  .modal-title { font-size: 18px; font-weight: 700; color: var(--emerald); margin-bottom: 6px; }
  .modal-song {
    font-size: 14px;
    color: var(--text);
    line-height: 1.4;
    margin-bottom: 14px;
    word-break: break-word;
  }
  .modal-btn {
    width: 100%;
    background: rgba(52, 211, 153, 0.2);
    border-color: var(--emerald);
    color: #ecfdf5;
    padding: 9px 14px;
  }
</style>
</head>
<body>
<header>
  <div class="top-row">
    <div class="brand">🎤 Karapaoke 遙控點歌</div>
    <span class="badge" id="modeBadge">連線中...</span>
  </div>
  <div class="now-playing" id="nowPlaying">讀取狀態中...</div>
  <div class="ctrl-row">
    <button id="pauseBtn" onclick="sendCtrl('pause')">⏸ 暫停</button>
    <button class="btn-cut" onclick="sendCtrl('skip')">⏭ 遠端卡歌</button>
    <button onclick="sendCtrl('favorite')">★ 收藏</button>
  </div>
  <div class="vol-row">
    <span>🔊 音量</span>
    <input type="range" id="volSlider" min="0" max="100" value="80" oninput="onVolInput(this.value)" />
    <span id="volVal" style="min-width:30px; text-align:right;">80</span>
  </div>
</header>

<div class="container">
  <form class="search-box" onsubmit="doSearch(event)">
    <input id="q" type="text" placeholder="輸入歌名 或 貼上 YouTube 網址..." autocomplete="off" />
    <button type="submit" class="btn-primary" id="searchBtn" style="padding:10px 14px;">搜尋</button>
  </form>

  <div class="tabs">
    <button class="tab active" data-tab="search" onclick="switchTab('search')">🔍 搜尋</button>
    <button class="tab" data-tab="queue" onclick="switchTab('queue')">📋 待播 (<span id="qCount">0</span>)</button>
    <button class="tab" data-tab="history" onclick="switchTab('history')">🕒 歷史</button>
    <button class="tab" data-tab="favorites" onclick="switchTab('favorites')">★ 收藏</button>
  </div>

  <div id="view-search" class="list"><div class="empty">輸入歌名搜尋，或直接貼上 YouTube 連結點歌 🎶</div></div>
  <div id="view-queue" class="list" style="display:none;"></div>
  <div id="view-history" class="list" style="display:none;"></div>
  <div id="view-favorites" class="list" style="display:none;"></div>
</div>

<div class="toast" id="toast"></div>

<div class="modal-backdrop" id="orderModal" onclick="closeOrderModal()">
  <div class="modal-card" onclick="event.stopPropagation()">
    <div class="modal-icon" id="modalIcon">✅</div>
    <div class="modal-title" id="modalTitle">點歌成功！</div>
    <div class="modal-song" id="modalSong"></div>
    <button class="modal-btn" onclick="closeOrderModal()">知道了</button>
  </div>
</div>

<script>
let activeTab = 'search';
let state = { queue: [], history: [], favorites: [] };
let searchResults = [];
let volDragging = false;
let volTimer = null;

function esc(s) {
  return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function fmtDur(sec) {
  if (!sec) return '--:--';
  sec = Math.floor(sec);
  const m = Math.floor(sec / 60), s = sec % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}
function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.display = 'block';
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.style.display = 'none'; }, 2200);
}
function showOrderModal(title, songName, icon = '✅') {
  const el = document.getElementById('orderModal');
  document.getElementById('modalIcon').textContent = icon;
  document.getElementById('modalTitle').textContent = title;
  document.getElementById('modalSong').textContent = songName;
  el.classList.add('open');
  clearTimeout(el._t);
  el._t = setTimeout(closeOrderModal, 1800);
}
function closeOrderModal() {
  const el = document.getElementById('orderModal');
  clearTimeout(el._t);
  el.classList.remove('open');
}
function switchTab(t) {
  activeTab = t;
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === t));
  ['search', 'queue', 'history', 'favorites'].forEach(k => {
    document.getElementById('view-' + k).style.display = k === t ? 'flex' : 'none';
  });
}

async function fetchState() {
  try {
    const r = await fetch('/api/state');
    if (!r.ok) return;
    state = await r.json();
    renderHeader();
    renderQueue();
    renderHistory();
    renderFavorites();
  } catch (e) {}
}

function renderHeader() {
  const badge = document.getElementById('modeBadge');
  const map = { bg: ['背景音樂', ''], song: ['唱歌中', 'song'], gap: ['間奏過場', 'gap'] };
  const [txt, cls] = map[state.mode] || [state.mode, ''];
  badge.textContent = txt;
  badge.className = 'badge ' + cls;
  document.getElementById('nowPlaying').textContent = state.now_playing || 'Nothing playing';
  document.getElementById('pauseBtn').textContent = state.paused ? '▶ 繼續' : '⏸ 暫停';
  document.getElementById('qCount').textContent = (state.queue || []).length;
  if (!volDragging && typeof state.volume === 'number') {
    document.getElementById('volSlider').value = state.volume;
    document.getElementById('volVal').textContent = state.volume;
  }
}

function renderSearch() {
  const el = document.getElementById('view-search');
  if (!searchResults.length) {
    el.innerHTML = '<div class="empty">找不到結果，換個關鍵字試試</div>';
    return;
  }
  el.innerHTML = searchResults.map((r, i) => `
    <div class="item">
      <div>
        <div class="item-title">${esc(r.title)}</div>
        <div class="item-meta">${esc(r.channel || '')} · ${fmtDur(r.duration)}</div>
      </div>
      <div class="item-actions">
        <button class="btn-sm btn-primary" onclick="enqueueFrom('search', ${i}, false, this)">➕ 點歌</button>
        <button class="btn-sm btn-top" onclick="enqueueFrom('search', ${i}, true, this)">⚡ 插播</button>
      </div>
    </div>
  `).join('');
}

function renderQueue() {
  const el = document.getElementById('view-queue');
  const q = state.queue || [];
  if (!q.length) {
    el.innerHTML = '<div class="empty">目前沒有待播歌曲，快去點歌吧！</div>';
    return;
  }
  el.innerHTML = q.map((s, i) => `
    <div class="item">
      <div>
        <div class="item-title">#${i + 1} ${esc(s.title)}</div>
        <div class="item-meta">${fmtDur(s.duration)}</div>
      </div>
      <div class="item-actions">
        ${i > 0 ? `<button class="btn-sm btn-top" onclick="sendCtrl('move_top', ${i})">⚡ 插播</button>` : ''}
        ${i > 0 ? `<button class="btn-sm" onclick="sendCtrl('move_up', ${i})">▲</button>` : ''}
        ${i < q.length - 1 ? `<button class="btn-sm" onclick="sendCtrl('move_down', ${i})">▼</button>` : ''}
        <button class="btn-sm btn-cut" onclick="sendCtrl('remove', ${i})">✕ 移除</button>
      </div>
    </div>
  `).join('');
}

function renderHistory() {
  const el = document.getElementById('view-history');
  const list = state.history || [];
  if (!list.length) {
    el.innerHTML = '<div class="empty">尚無點歌歷史</div>';
    return;
  }
  el.innerHTML = list.map((s, i) => `
    <div class="item">
      <div>
        <div class="item-title">${esc(s.title)}</div>
        <div class="item-meta">${esc((s.played_at || '').replace('T', ' '))}</div>
      </div>
      <div class="item-actions">
        <button class="btn-sm btn-primary" onclick="enqueueFrom('history', ${i}, false, this)">➕ 再唱一次</button>
        <button class="btn-sm btn-top" onclick="enqueueFrom('history', ${i}, true, this)">⚡ 插播</button>
      </div>
    </div>
  `).join('');
}

function renderFavorites() {
  const el = document.getElementById('view-favorites');
  const list = state.favorites || [];
  if (!list.length) {
    el.innerHTML = '<div class="empty">尚無收藏歌曲</div>';
    return;
  }
  el.innerHTML = list.map((s, i) => `
    <div class="item">
      <div>
        <div class="item-title">${esc(s.title)}</div>
        <div class="item-meta">${fmtDur(s.duration)}</div>
      </div>
      <div class="item-actions">
        <button class="btn-sm btn-primary" onclick="enqueueFrom('favorites', ${i}, false, this)">➕ 點歌</button>
        <button class="btn-sm btn-top" onclick="enqueueFrom('favorites', ${i}, true, this)">⚡ 插播</button>
      </div>
    </div>
  `).join('');
}

async function doSearch(ev) {
  ev.preventDefault();
  const q = document.getElementById('q').value.trim();
  if (!q) return;
  const btn = document.getElementById('searchBtn');
  btn.disabled = true;
  btn.textContent = '...';
  switchTab('search');
  document.getElementById('view-search').innerHTML = '<div class="empty">搜尋 / 解析中...</div>';
  try {
    const r = await fetch('/api/search?q=' + encodeURIComponent(q));
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || '搜尋失敗');
    searchResults = data.results || [];
    renderSearch();
    if (data.is_url && searchResults.length === 1) {
      await enqueueSong(searchResults[0], false);
      document.getElementById('q').value = '';
    }
  } catch (e) {
    document.getElementById('view-search').innerHTML = `<div class="empty">錯誤：${esc(e.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = '搜尋';
  }
}

async function enqueueFrom(src, idx, top, btnEl) {
  const list = src === 'search' ? searchResults : (state[src] || []);
  const song = list[idx];
  if (!song) return;
  await enqueueSong(song, top, btnEl);
}

async function enqueueSong(song, top, btnEl) {
  const origText = btnEl ? btnEl.textContent : '';
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.textContent = '點歌中...';
  }
  try {
    const r = await fetch('/api/enqueue', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...song, top: !!top }),
    });
    if (!r.ok) throw new Error('點歌失敗');
    showOrderModal(top ? '插播成功！' : '點歌成功！', song.title, top ? '⚡' : '✅');
    if (btnEl) {
      btnEl.classList.add('btn-done');
      btnEl.textContent = top ? '✓ 已插播' : '✓ 已點歌';
      setTimeout(() => {
        btnEl.classList.remove('btn-done');
        btnEl.textContent = origText;
        btnEl.disabled = false;
      }, 1800);
    }
    fetchState();
  } catch (e) {
    showToast('❌ ' + e.message);
    if (btnEl) {
      btnEl.textContent = origText;
      btnEl.disabled = false;
    }
  }
}

async function sendCtrl(action, value) {
  try {
    const r = await fetch('/api/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, value }),
    });
    if (r.ok) {
      const labels = {
        skip: '⏭ 已卡歌',
        pause: '⏯ 已切換暫停/繼續',
        favorite: '★ 已加入收藏',
        remove: '✕ 已移除歌曲',
        move_top: '⚡ 已移至下一首',
      };
      if (labels[action]) showToast(labels[action]);
      setTimeout(fetchState, 250);
    }
  } catch (e) {}
}

function onVolInput(v) {
  volDragging = true;
  document.getElementById('volVal').textContent = v;
  clearTimeout(volTimer);
  volTimer = setTimeout(() => {
    sendCtrl('volume', Number(v));
    setTimeout(() => { volDragging = false; }, 400);
  }, 120);
}

fetchState();
setInterval(fetchState, 2000);
</script>
</body>
</html>
"""
