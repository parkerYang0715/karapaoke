"""Embedded mobile-first HTML5 web UI for phone song ordering and remote control (ZH / EN)."""

MOBILE_HTML = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
<title>Karapaoke Remote</title>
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
  .top-right {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .brand { font-weight: 700; font-size: 15.5px; }
  .badge {
    font-size: 11px;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.16);
    color: var(--cyan);
    border: 1px solid rgba(56, 189, 248, 0.35);
    white-space: nowrap;
  }
  .badge.song { background: rgba(52, 211, 153, 0.16); color: var(--emerald); border-color: rgba(52, 211, 153, 0.4); }
  .badge.gap { background: rgba(251, 191, 36, 0.16); color: var(--amber); border-color: rgba(251, 191, 36, 0.4); }
  .lang-btn {
    font-size: 11.5px;
    font-weight: 700;
    padding: 4px 9px;
    border-radius: 999px;
    background: rgba(167, 139, 250, 0.16);
    border: 1px solid rgba(167, 139, 250, 0.45);
    color: #e9d5ff;
    white-space: nowrap;
  }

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
  .btn-done {
    background: rgba(52, 211, 153, 0.24) !important;
    border-color: var(--emerald) !important;
    color: #d1fae5 !important;
  }
  .vol-row {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 12px;
    color: var(--muted);
    margin-bottom: 8px;
  }
  .ktv-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    flex-wrap: wrap;
  }
  .ktv-group {
    display: flex;
    align-items: center;
    gap: 4px;
  }
  .btn-xs {
    padding: 5px 8px;
    font-size: 11.5px;
    border-radius: 7px;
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
    <div class="brand" id="brandTitle">🎤 Karapaoke 遙控點歌</div>
    <div class="top-right">
      <span class="badge" id="modeBadge">連線中...</span>
      <button class="lang-btn" id="langBtn" onclick="toggleLang()">EN</button>
    </div>
  </div>
  <div class="now-playing" id="nowPlaying">讀取狀態中...</div>
  <div class="ctrl-row">
    <button id="pauseBtn" onclick="sendCtrl('pause')">⏸ 暫停</button>
    <button class="btn-cut" id="skipBtn" onclick="sendCtrl('skip')">⏭ 遠端卡歌</button>
    <button id="favBtn" onclick="sendCtrl('favorite')">★ 收藏</button>
  </div>
  <div class="vol-row">
    <span id="volLabel">🔊 音量</span>
    <input type="range" id="volSlider" min="0" max="100" value="80" oninput="onVolInput(this.value)" />
    <span id="volVal" style="min-width:30px; text-align:right;">80</span>
  </div>
  <div class="ktv-row">
    <div class="ktv-group">
      <button class="btn-xs" onclick="sendCtrl('pitch_down')">♭ -1</button>
      <button class="btn-xs btn-top" id="pitchBtn" onclick="sendCtrl('pitch_reset')">Key 0</button>
      <button class="btn-xs" onclick="sendCtrl('pitch_up')">♯ +1</button>
    </div>
    <div class="ktv-group">
      <button class="btn-xs btn-primary" id="lyricsBtn" onclick="sendCtrl('lyrics_toggle')">🔤 拼音: 開</button>
      <button class="btn-xs" onclick="sendCtrl('lyrics_earlier')">-0.5s</button>
      <button class="btn-xs" onclick="sendCtrl('lyrics_later')">+0.5s</button>
    </div>
  </div>
</header>

<div class="container">
  <form class="search-box" onsubmit="doSearch(event)">
    <input id="q" type="text" placeholder="輸入歌名 或 貼上 YouTube 網址..." autocomplete="off" />
    <button type="submit" class="btn-primary" id="searchBtn" style="padding:10px 14px;">搜尋</button>
  </form>

  <div class="tabs">
    <button class="tab active" data-tab="search" id="tabSearch" onclick="switchTab('search')">🔍 搜尋</button>
    <button class="tab" data-tab="queue" id="tabQueue" onclick="switchTab('queue')">📋 待播 (<span id="qCount">0</span>)</button>
    <button class="tab" data-tab="history" id="tabHistory" onclick="switchTab('history')">🕒 歷史</button>
    <button class="tab" data-tab="favorites" id="tabFavorites" onclick="switchTab('favorites')">★ 收藏</button>
  </div>

  <div id="view-search" class="list"></div>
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
    <button class="modal-btn" id="modalOkBtn" onclick="closeOrderModal()">知道了</button>
  </div>
</div>

<script>
const I18N = {
  zh: {
    pageTitle: 'Karapaoke 手機點歌遙控器',
    brand: '🎤 Karapaoke 遙控點歌',
    langSwitch: 'EN',
    connecting: '連線中...',
    loadingState: '讀取狀態中...',
    modeBg: '背景音樂',
    modeSong: '唱歌中',
    modeGap: '間奏過場',
    nothingPlaying: '目前無播放',
    pause: '⏸ 暫停',
    resume: '▶ 繼續',
    skip: '⏭ 遠端卡歌',
    fav: '★ 收藏',
    vol: '🔊 音量',
    searchPlaceholder: '輸入歌名 或 貼上 YouTube 網址...',
    searchBtn: '搜尋',
    tabSearch: '🔍 搜尋',
    tabQueue: '📋 待播',
    tabHistory: '🕒 歷史',
    tabFavorites: '★ 收藏',
    searchHint: '輸入歌名搜尋，或直接貼上 YouTube 連結點歌 🎶',
    searching: '搜尋 / 解析中...',
    noResults: '找不到結果，換個關鍵字試試',
    searchFailed: '搜尋失敗',
    errorPrefix: '錯誤：',
    emptyQueue: '目前沒有待播歌曲，快去點歌吧！',
    emptyHistory: '尚無點歌歷史',
    emptyFavorites: '尚無收藏歌曲',
    btnQueue: '➕ 點歌',
    btnReplay: '➕ 再唱一次',
    btnInsert: '⚡ 插播',
    btnRemove: '✕ 移除',
    ordering: '點歌中...',
    ordered: '✓ 已點歌',
    inserted: '✓ 已插播',
    orderSuccessTitle: '點歌成功！',
    insertSuccessTitle: '插播成功！',
    orderFailed: '點歌失敗',
    modalOk: '知道了',
    toastSkip: '⏭ 已卡歌',
    toastPause: '⏯ 已切換暫停/繼續',
    toastFav: '★ 已加入收藏',
    toastRemove: '✕ 已移除歌曲',
    toastMoveTop: '⚡ 已移至下一首',
    lyricsOn: '🔤 拼音: 開',
    lyricsOff: '🔤 拼音: 關',
    toastPitch: '🎵 已調整 Key',
    toastLyrics: '🔤 已更新羅馬拼音設定',
  },
  en: {
    pageTitle: 'Karapaoke Mobile Remote',
    brand: '🎤 Karapaoke Remote',
    langSwitch: '中文',
    connecting: 'Connecting...',
    loadingState: 'Loading...',
    modeBg: 'BGM',
    modeSong: 'Singing',
    modeGap: 'Intermission',
    nothingPlaying: 'Nothing playing',
    pause: '⏸ Pause',
    resume: '▶ Resume',
    skip: '⏭ Skip Song',
    fav: '★ Fav',
    vol: '🔊 Vol',
    searchPlaceholder: 'Search song or paste YouTube URL...',
    searchBtn: 'Go',
    tabSearch: '🔍 Search',
    tabQueue: '📋 Queue',
    tabHistory: '🕒 History',
    tabFavorites: '★ Favs',
    searchHint: 'Search a song or paste a YouTube link to queue 🎶',
    searching: 'Searching / loading...',
    noResults: 'No results found. Try another query.',
    searchFailed: 'Search failed',
    errorPrefix: 'Error: ',
    emptyQueue: 'Queue is empty. Add a song to start singing!',
    emptyHistory: 'No play history yet',
    emptyFavorites: 'No favorite songs yet',
    btnQueue: '➕ Queue',
    btnReplay: '➕ Replay',
    btnInsert: '⚡ Play Next',
    btnRemove: '✕ Remove',
    ordering: 'Adding...',
    ordered: '✓ Queued',
    inserted: '✓ Next!',
    orderSuccessTitle: 'Added to Queue!',
    insertSuccessTitle: 'Queued Next!',
    orderFailed: 'Failed to queue song',
    modalOk: 'OK',
    toastSkip: '⏭ Skipped',
    toastPause: '⏯ Toggled Pause/Resume',
    toastFav: '★ Added to Favorites',
    toastRemove: '✕ Removed from Queue',
    toastMoveTop: '⚡ Moved to Next',
    lyricsOn: '🔤 Romaji: ON',
    lyricsOff: '🔤 Romaji: OFF',
    toastPitch: '🎵 Key updated',
    toastLyrics: '🔤 Lyrics updated',
  }
};

let lang = (() => {
  try {
    const saved = localStorage.getItem('karapaoke_lang');
    if (saved === 'zh' || saved === 'en') return saved;
  } catch (e) {}
  return (navigator.language || '').toLowerCase().startsWith('zh') ? 'zh' : 'en';
})();

let activeTab = 'search';
let state = { queue: [], history: [], favorites: [] };
let searchResults = [];
let hasSearched = false;
let volDragging = false;
let volTimer = null;

function t(key) {
  return (I18N[lang] && I18N[lang][key]) || I18N.zh[key] || key;
}

function toggleLang() {
  lang = lang === 'zh' ? 'en' : 'zh';
  try { localStorage.setItem('karapaoke_lang', lang); } catch (e) {}
  applyLang();
}

function applyLang() {
  document.documentElement.lang = lang === 'zh' ? 'zh-Hant' : 'en';
  document.title = t('pageTitle');
  document.getElementById('brandTitle').textContent = t('brand');
  document.getElementById('langBtn').textContent = t('langSwitch');
  document.getElementById('skipBtn').textContent = t('skip');
  document.getElementById('favBtn').textContent = t('fav');
  document.getElementById('volLabel').textContent = t('vol');
  document.getElementById('q').placeholder = t('searchPlaceholder');
  const sBtn = document.getElementById('searchBtn');
  if (!sBtn.disabled) sBtn.textContent = t('searchBtn');
  document.getElementById('tabSearch').textContent = t('tabSearch');
  document.getElementById('tabQueue').innerHTML = `${t('tabQueue')} (<span id="qCount">${(state.queue || []).length}</span>)`;
  document.getElementById('tabHistory').textContent = t('tabHistory');
  document.getElementById('tabFavorites').textContent = t('tabFavorites');
  document.getElementById('modalOkBtn').textContent = t('modalOk');
  renderHeader();
  renderSearch();
  renderQueue();
  renderHistory();
  renderFavorites();
}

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
function switchTab(tab) {
  activeTab = tab;
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
  ['search', 'queue', 'history', 'favorites'].forEach(k => {
    document.getElementById('view-' + k).style.display = k === tab ? 'flex' : 'none';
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
  const map = { bg: [t('modeBg'), ''], song: [t('modeSong'), 'song'], gap: [t('modeGap'), 'gap'] };
  const [txt, cls] = map[state.mode] || [t('connecting'), ''];
  badge.textContent = txt;
  badge.className = 'badge ' + cls;
  document.getElementById('nowPlaying').textContent = state.now_playing || t('nothingPlaying');
  document.getElementById('pauseBtn').textContent = state.paused ? t('resume') : t('pause');
  const qEl = document.getElementById('qCount');
  if (qEl) qEl.textContent = (state.queue || []).length;
  const p = Number(state.pitch_shift || 0);
  const pBtn = document.getElementById('pitchBtn');
  if (pBtn) pBtn.textContent = `Key ${p > 0 ? '+' + p : p}`;
  const lBtn = document.getElementById('lyricsBtn');
  if (lBtn) lBtn.textContent = state.lyrics_enabled === false ? t('lyricsOff') : t('lyricsOn');
  if (!volDragging && typeof state.volume === 'number') {
    document.getElementById('volSlider').value = state.volume;
    document.getElementById('volVal').textContent = state.volume;
  }
}

function renderSearch() {
  const el = document.getElementById('view-search');
  if (!hasSearched) {
    el.innerHTML = `<div class="empty">${esc(t('searchHint'))}</div>`;
    return;
  }
  if (!searchResults.length) {
    el.innerHTML = `<div class="empty">${esc(t('noResults'))}</div>`;
    return;
  }
  el.innerHTML = searchResults.map((r, i) => `
    <div class="item">
      <div>
        <div class="item-title">${esc(r.title)}</div>
        <div class="item-meta">${esc(r.channel || '')} · ${fmtDur(r.duration)}</div>
      </div>
      <div class="item-actions">
        <button class="btn-sm btn-primary" onclick="enqueueFrom('search', ${i}, false, this)">${esc(t('btnQueue'))}</button>
        <button class="btn-sm btn-top" onclick="enqueueFrom('search', ${i}, true, this)">${esc(t('btnInsert'))}</button>
      </div>
    </div>
  `).join('');
}

function renderQueue() {
  const el = document.getElementById('view-queue');
  const q = state.queue || [];
  if (!q.length) {
    el.innerHTML = `<div class="empty">${esc(t('emptyQueue'))}</div>`;
    return;
  }
  el.innerHTML = q.map((s, i) => `
    <div class="item">
      <div>
        <div class="item-title">#${i + 1} ${esc(s.title)}</div>
        <div class="item-meta">${fmtDur(s.duration)}</div>
      </div>
      <div class="item-actions">
        ${i > 0 ? `<button class="btn-sm btn-top" onclick="sendCtrl('move_top', ${i})">${esc(t('btnInsert'))}</button>` : ''}
        ${i > 0 ? `<button class="btn-sm" onclick="sendCtrl('move_up', ${i})">▲</button>` : ''}
        ${i < q.length - 1 ? `<button class="btn-sm" onclick="sendCtrl('move_down', ${i})">▼</button>` : ''}
        <button class="btn-sm btn-cut" onclick="sendCtrl('remove', ${i})">${esc(t('btnRemove'))}</button>
      </div>
    </div>
  `).join('');
}

function renderHistory() {
  const el = document.getElementById('view-history');
  const list = state.history || [];
  if (!list.length) {
    el.innerHTML = `<div class="empty">${esc(t('emptyHistory'))}</div>`;
    return;
  }
  el.innerHTML = list.map((s, i) => `
    <div class="item">
      <div>
        <div class="item-title">${esc(s.title)}</div>
        <div class="item-meta">${esc((s.played_at || '').replace('T', ' '))}</div>
      </div>
      <div class="item-actions">
        <button class="btn-sm btn-primary" onclick="enqueueFrom('history', ${i}, false, this)">${esc(t('btnReplay'))}</button>
        <button class="btn-sm btn-top" onclick="enqueueFrom('history', ${i}, true, this)">${esc(t('btnInsert'))}</button>
      </div>
    </div>
  `).join('');
}

function renderFavorites() {
  const el = document.getElementById('view-favorites');
  const list = state.favorites || [];
  if (!list.length) {
    el.innerHTML = `<div class="empty">${esc(t('emptyFavorites'))}</div>`;
    return;
  }
  el.innerHTML = list.map((s, i) => `
    <div class="item">
      <div>
        <div class="item-title">${esc(s.title)}</div>
        <div class="item-meta">${fmtDur(s.duration)}</div>
      </div>
      <div class="item-actions">
        <button class="btn-sm btn-primary" onclick="enqueueFrom('favorites', ${i}, false, this)">${esc(t('btnQueue'))}</button>
        <button class="btn-sm btn-top" onclick="enqueueFrom('favorites', ${i}, true, this)">${esc(t('btnInsert'))}</button>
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
  hasSearched = true;
  switchTab('search');
  document.getElementById('view-search').innerHTML = `<div class="empty">${esc(t('searching'))}</div>`;
  try {
    const r = await fetch('/api/search?q=' + encodeURIComponent(q));
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || t('searchFailed'));
    searchResults = data.results || [];
    renderSearch();
    if (data.is_url && searchResults.length === 1) {
      await enqueueSong(searchResults[0], false);
      document.getElementById('q').value = '';
    }
  } catch (e) {
    document.getElementById('view-search').innerHTML = `<div class="empty">${esc(t('errorPrefix') + e.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = t('searchBtn');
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
    btnEl.textContent = t('ordering');
  }
  try {
    const r = await fetch('/api/enqueue', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...song, top: !!top }),
    });
    if (!r.ok) throw new Error(t('orderFailed'));
    showOrderModal(top ? t('insertSuccessTitle') : t('orderSuccessTitle'), song.title, top ? '⚡' : '✅');
    if (btnEl) {
      btnEl.classList.add('btn-done');
      btnEl.textContent = top ? t('inserted') : t('ordered');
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
        skip: t('toastSkip'),
        pause: t('toastPause'),
        favorite: t('toastFav'),
        remove: t('toastRemove'),
        move_top: t('toastMoveTop'),
        pitch_down: t('toastPitch'),
        pitch_up: t('toastPitch'),
        pitch_reset: t('toastPitch'),
        lyrics_toggle: t('toastLyrics'),
        lyrics_earlier: t('toastLyrics'),
        lyrics_later: t('toastLyrics'),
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

applyLang();
fetchState();
setInterval(fetchState, 2000);
</script>
</body>
</html>
"""
