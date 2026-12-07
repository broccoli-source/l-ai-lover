/* L · AI 恋人 前端逻辑 */
const $ = (id) => document.getElementById(id);

const el = {
  charList: $('charList'),
  mainView: $('mainView'),
  messages: $('messages'),
  headerAvatar: $('headerAvatar'),
  headerName: $('headerName'),
  moodChip: $('moodChip'),
  input: $('input'),
  composer: $('composer'),
  btnSend: $('btnSend'),
  overlay: $('overlay'),
  memoryDrawer: $('memoryDrawer'),
  memoryList: $('memoryList'),
  toastBox: $('toasts'),
  settingsModal: $('settingsModal'),
  settingsForm: $('settingsForm'),
  setProvider: $('setProvider'),
  openaiGroup: $('openaiGroup'),
  ollamaGroup: $('ollamaGroup'),
  setApiBase: $('setApiBase'),
  setApiKey: $('setApiKey'),
  setClearKey: $('setClearKey'),
  setModel: $('setModel'),
  setOllamaBase: $('setOllamaBase'),
  setOllamaModel: $('setOllamaModel'),
  setTemperature: $('setTemperature'),
  setAvatarInput: $('setAvatarInput'),
  setAvatarPreview: $('setAvatarPreview'),
  setCharName: $('setCharName'),
  setCharPersona: $('setCharPersona'),
  setCharGreeting: $('setCharGreeting'),
  setTtsEnabled: $('setTtsEnabled'),
  setTtsKey: $('setTtsKey'),
  setClearTtsKey: $('setClearTtsKey'),
  setTtsRegion: $('setTtsRegion'),
  setTtsVoice: $('setTtsVoice'),
  btnTtsPreview: $('btnTtsPreview'),
  btnTtsStop: $('btnTtsStop'),
  cropOverlay: $('cropOverlay'),
  cropCanvas: $('cropCanvas'),
  cropZoom: $('cropZoom'),
  cropConfirm: $('cropConfirm'),
  cropCancel: $('cropCancel'),
  cropClose: $('cropClose'),
  loginGate: $('loginGate'),
  authTabs: $('authTabs'),
  authForm: $('authForm'),
  authUsername: $('authUsername'),
  authNickname: $('authNickname'),
  authPassword: $('authPassword'),
  authSubmit: $('authSubmit'),
  authHint: $('authHint'),
  sideUser: $('sideUser'),
  sideUserAvatar: $('sideUserAvatar'),
  sideUserName: $('sideUserName'),
  sideUserId: $('sideUserId'),
  profileModal: $('profileModal'),
  profileAvatar: $('profileAvatar'),
  profileNick: $('profileNick'),
  profileBadge: $('profileBadge'),
  profileUid: $('profileUid'),
  profileDate: $('profileDate'),
  profileNickInput: $('profileNickInput'),
  profileCall: $('profileCall'),
  profileGender: $('profileGender'),
  profileAge: $('profileAge'),
  userAvatarInput: $('userAvatarInput'),
  btnCopyUid: $('btnCopyUid'),
  btnSaveProfile: $('btnSaveProfile'),
  pwOld: $('pwOld'),
  pwNew: $('pwNew'),
  btnChangePw: $('btnChangePw'),
  btnLogout: $('btnLogout'),
  setBgInput: $('setBgInput'),
  bgPreview: $('bgPreview'),
  setProactive: $('setProactive'),
  setNotify: $('setNotify'),
  quoteBar: $('quoteBar'),
  quoteText: $('quoteText'),
  quoteLabel: $('quoteLabel'),
  btnCancelQuote: $('btnCancelQuote'),
};

const state = {
  character: null,
  settings: null,
  user: null,
  streaming: false,
  quote: null,
};

/* ---------------- 通用工具 ---------------- */
async function api(path, options = {}) {
  const opts = { ...options };
  if (!(opts.body instanceof FormData)) {
    opts.headers = { ...(opts.headers || {}), 'Content-Type': 'application/json' };
    if (opts.body && typeof opts.body !== 'string') opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, opts);
  if (res.status === 401) showAuthGate();
  if (!res.ok) {
    let msg = `请求失败（${res.status}）`;
    try {
      const data = await res.json();
      if (data.detail) msg = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    } catch (_) { /* ignore */ }
    throw new Error(msg);
  }
  if (res.status === 204) return {};
  return res.json();
}

function toast(message, type = '', duration = 3200) {
  const node = document.createElement('div');
  node.className = 'toast' + (type ? ' ' + type : '');
  node.textContent = message;
  el.toastBox.appendChild(node);
  setTimeout(() => {
    node.style.transition = 'opacity .3s, transform .3s';
    node.style.opacity = '0';
    node.style.transform = 'translateY(8px)';
    setTimeout(() => node.remove(), 320);
  }, duration);
}

function escapeHtml(text) {
  return String(text ?? '').replace(/[&<>"']/g, (m) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[m]));
}

function formatText(text) {
  let html = escapeHtml(text || '');
  html = html.replace(/\*([^*\n]+)\*/g, '<em>$1</em>');
  return html.replace(/\n/g, '<br>');
}

function makeAvatar(char, size) {
  const div = document.createElement('div');
  div.className = 'avatar ' + size;
  if (char && char.avatar) {
    const img = document.createElement('img');
    img.src = '/media/' + char.avatar;
    img.alt = char.name || '';
    div.appendChild(img);
  } else {
    div.textContent = char && char.name ? char.name.slice(0, 1) : 'L';
  }
  return div;
}

function setAvatar(container, char) {
  container.innerHTML = '';
  if (char && char.avatar) {
    const img = document.createElement('img');
    img.src = '/media/' + char.avatar;
    img.alt = char.name || '';
    container.appendChild(img);
  } else {
    container.textContent = char && char.name ? char.name.slice(0, 1) : 'L';
  }
}

function scrollBottom() {
  requestAnimationFrame(() => {
    el.messages.scrollTop = el.messages.scrollHeight;
  });
}

/* ---------------- 角色信息 ---------------- */
function renderCharCard() {
  el.charList.innerHTML = '';
  const char = state.character;
  if (!char) return;
  const card = document.createElement('div');
  card.className = 'char-card';
  card.appendChild(makeAvatar(char, 'md'));

  const meta = document.createElement('div');
  meta.className = 'meta';
  const name = document.createElement('div');
  name.className = 'cname';
  name.textContent = char.name;
  const sub = document.createElement('div');
  sub.className = 'caff';
  sub.textContent = '专属恋人';
  meta.append(name, sub);
  card.appendChild(meta);

  card.addEventListener('click', openSettingsModal);
  el.charList.appendChild(card);
}

function renderHeader() {
  const char = state.character;
  if (!char) return;
  el.headerName.textContent = char.name;
  setAvatar(el.headerAvatar, char);
  setAvatar(el.setAvatarPreview, char);
}

async function loadCharacter() {
  const data = await api('/api/characters');
  const characters = data.characters || [];
  if (!characters.length) {
    toast('没有找到角色数据，请重启程序', 'error', 6000);
    return;
  }
  state.character = characters[0];
  renderCharCard();
  renderHeader();
  await loadMessages();
}

/* ---------------- 消息 ---------------- */
let lastMsgTime = 0;

function messageTimestamp(value) {
  if (!value) return Date.now();
  const ts = new Date(String(value).replace(' ', 'T')).getTime();
  return Number.isNaN(ts) ? Date.now() : ts;
}

function formatDivider(ts) {
  const d = new Date(ts);
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  const hm = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  if (d.toDateString() === now.toDateString()) return hm;
  const year = d.getFullYear() === now.getFullYear() ? '' : `${d.getFullYear()}年`;
  return `${year}${d.getMonth() + 1}月${d.getDate()}日 ${hm}`;
}

/* 两条消息间隔超过 5 分钟时插入时间分隔（微信式） */
function maybeTimeDivider(timeValue) {
  const ts = messageTimestamp(timeValue);
  if (lastMsgTime && ts - lastMsgTime < 5 * 60 * 1000) {
    lastMsgTime = ts;
    return;
  }
  const div = document.createElement('div');
  div.className = 'day-divider';
  div.textContent = formatDivider(ts);
  el.messages.appendChild(div);
  lastMsgTime = ts;
}

function splitActionText(text) {
  const actions = [];
  const rest = (text || '').replace(/\*([^*\n]+)\*/g, (_, action) => {
    const item = action.trim();
    if (item) actions.push(item);
    return ' ';
  }).replace(/[ \t]{2,}/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
  return { rest, actions };
}

function appendMessage(role, text, mid = null, quote = null, timeValue = null, audio = null) {
  maybeTimeDivider(timeValue);
  let display = text || '';
  let actions = [];
  if (role === 'assistant') {
    const split = splitActionText(display);
    display = split.rest;
    actions = split.actions;
  }
  const row = document.createElement('div');
  row.className = 'msg ' + role;
  row.dataset.role = role;
  row.dataset.text = display;
  if (mid) row.dataset.mid = String(mid);
  if (role === 'assistant') {
    row.appendChild(makeAvatar(state.character, 'sm'));
  }
  const body = document.createElement('div');
  body.className = 'msg-body';

  // 动作描写不放进气泡，单独作为页面上的小字提示
  if (actions.length) {
    const note = document.createElement('div');
    note.className = 'action-line';
    note.textContent = actions.join(' · ');
    body.appendChild(note);
  }

  if (display) {
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    if (quote) {
      const quoted = document.createElement('div');
      quoted.className = 'quote-block';
      quoted.innerHTML = formatText(quote);
      bubble.appendChild(quoted);
      const content = document.createElement('div');
      content.innerHTML = formatText(display);
      bubble.appendChild(content);
    } else {
      bubble.innerHTML = formatText(display);
    }
    body.appendChild(bubble);
  }

  if (audio) attachAudio(row, audio);

  row.appendChild(body);
  el.messages.appendChild(row);
  bindMessageMenu(row);
  scrollBottom();
  return row;
}

/* ---------------- 消息菜单：复制 / 引用 / 撤回 / 删除 / 重新生成 ---------------- */
let activeMenu = null;

function closeMessageMenu() {
  if (activeMenu) {
    activeMenu.remove();
    activeMenu = null;
  }
}

function lastMessageRow() {
  const rows = el.messages.querySelectorAll('.msg');
  return rows.length ? rows[rows.length - 1] : null;
}

function bindMessageMenu(row) {
  row.addEventListener('contextmenu', (ev) => {
    ev.preventDefault();
    openMessageMenu(row, ev.clientX, ev.clientY);
  });
  let timer = null;
  const cancel = () => {
    if (timer) {
      clearTimeout(timer);
      timer = null;
    }
  };
  row.addEventListener('touchstart', (ev) => {
    cancel();
    const touch = ev.touches[0];
    if (!touch) return;
    timer = setTimeout(() => openMessageMenu(row, touch.clientX, touch.clientY), 550);
  }, { passive: true });
  row.addEventListener('touchend', cancel);
  row.addEventListener('touchmove', cancel);
  row.addEventListener('touchcancel', cancel);
}

function openMessageMenu(row, x, y) {
  closeMessageMenu();
  const mid = row.dataset.mid;
  if (!mid || row.classList.contains('typing')) return;
  const role = row.dataset.role;
  const text = row.dataset.text || '';

  const items = [];
  if (text) items.push(['复制', () => copyText(text)]);
  if (text) items.push(['引用', () => startQuote(role, text)]);
  if (role === 'assistant' && row === lastMessageRow() && !state.streaming) {
    items.push(['重新生成', regenerate]);
  }
  if (role === 'user') items.push(['撤回', () => recallMessage(row), true]);
  items.push(['删除', () => deleteMessage(row), true]);

  const menu = document.createElement('div');
  menu.className = 'msg-menu';
  for (const [label, action, danger] of items) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = label;
    if (danger) btn.className = 'danger';
    btn.addEventListener('click', (ev) => {
      ev.stopPropagation();
      closeMessageMenu();
      action();
    });
    menu.appendChild(btn);
  }
  document.body.appendChild(menu);
  const rect = menu.getBoundingClientRect();
  const left = Math.max(8, Math.min(x, window.innerWidth - rect.width - 8));
  const top = Math.max(8, Math.min(y, window.innerHeight - rect.height - 8));
  menu.style.left = `${left}px`;
  menu.style.top = `${top}px`;
  activeMenu = menu;
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch (_) {
    const area = document.createElement('textarea');
    area.value = text;
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    document.execCommand('copy');
    area.remove();
  }
  toast('已复制');
}

function startQuote(role, text) {
  state.quote = { role, text };
  renderQuoteBar();
  el.input.focus();
}

function renderQuoteBar() {
  if (!state.quote) {
    el.quoteBar.classList.add('hidden');
    return;
  }
  const who = state.quote.role === 'user' ? '你' : (state.character?.name || 'L');
  el.quoteLabel.textContent = `引用 ${who}`;
  const text = state.quote.text;
  el.quoteText.textContent = text.length > 60 ? `${text.slice(0, 60)}…` : text;
  el.quoteBar.classList.remove('hidden');
}

function clearQuote() {
  state.quote = null;
  renderQuoteBar();
}

async function recallMessage(row) {
  const mid = row.dataset.mid;
  if (!mid || !state.character || !row.isConnected) return;
  try {
    await api(`/api/characters/${state.character.id}/messages/${mid}/recall`, { method: 'POST' });
    const notice = document.createElement('div');
    notice.className = 'notice';
    notice.textContent = '你撤回了一条消息';
    row.replaceWith(notice);
  } catch (err) {
    toast(err.message || '撤回失败', 'error');
  }
}

async function deleteMessage(row) {
  const mid = row.dataset.mid;
  if (!mid || !state.character) return;
  if (!window.confirm('删除这条消息？')) return;
  try {
    await api(`/api/characters/${state.character.id}/messages/${mid}`, { method: 'DELETE' });
    row.remove();
  } catch (err) {
    toast(err.message || '删除失败', 'error');
  }
}

function appendNotice(text, type = '') {
  const row = document.createElement('div');
  row.className = 'notice' + (type ? ' ' + type : '');
  row.textContent = text;
  el.messages.appendChild(row);
  scrollBottom();
}

function showTyping() {
  const row = document.createElement('div');
  row.className = 'msg assistant typing';
  row.appendChild(makeAvatar(state.character, 'sm'));
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  for (let i = 0; i < 3; i += 1) {
    const dot = document.createElement('span');
    dot.className = 'dot';
    bubble.appendChild(dot);
  }
  row.appendChild(bubble);
  el.messages.appendChild(row);
  scrollBottom();
  return row;
}

async function loadMessages() {
  if (!state.character) return;
  const data = await api(`/api/characters/${state.character.id}/messages`);
  el.messages.innerHTML = '';
  lastMsgTime = 0;
  if (!data.messages || !data.messages.length) {
    appendNotice('还没有聊天记录，说句话开始吧～');
    return;
  }
  for (const msg of data.messages) {
    if (msg.recalled) {
      const notice = document.createElement('div');
      notice.className = 'notice';
      notice.textContent = msg.role === 'user' ? '你撤回了一条消息' : '对方撤回了一条消息';
      el.messages.appendChild(notice);
      continue;
    }
    appendMessage(msg.role, msg.content, msg.id, msg.quote, msg.created_at, msg.audio);
  }
  scrollBottom();
}

/* ---------------- 发送消息 ---------------- */
async function sendMessage() {
  const text = el.input.value.trim();
  if (!text || state.streaming || !state.character) return;
  const quote = state.quote ? state.quote.text : '';

  el.input.value = '';
  autoResize();
  clearUnread();
  clearQuote();
  el.messages.querySelector('.notice')?.remove();
  const userRow = appendMessage('user', text, null, quote || null);
  resetIdle();

  state.streaming = true;
  el.btnSend.disabled = true;
  let typing = showTyping();
  let gotMessage = false;

  try {
    const res = await fetch(`/api/characters/${state.character.id}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, quote }),
    });
    if (!res.ok) {
      let msg = `请求失败（${res.status}）`;
      try {
        const data = await res.json();
        if (data.detail) msg = data.detail;
      } catch (_) { /* ignore */ }
      throw new Error(msg);
    }

    await consumeSSE(res, (ev) => {
      if (ev.type === 'start') {
        if (ev.mid && userRow) userRow.dataset.mid = String(ev.mid);
      } else if (ev.type === 'typing') {
        if (!typing) typing = showTyping();
      } else if (ev.type === 'message') {
        if (typing) {
          typing.remove();
          typing = null;
        }
        appendMessage('assistant', ev.text || '', ev.mid);
        gotMessage = true;
        resetIdle();
      } else if (ev.type === 'audio') {
        attachAudioByMid(ev.mid, ev.audio);
      } else if (ev.type === 'meta') {
        showMood(ev.mood);
        if (ev.memory) toast(`记住了：${ev.memory}`, 'memory', 4200);
        if (!el.memoryDrawer.classList.contains('hidden')) refreshMemories();
      } else if (ev.type === 'error') {
        throw new Error(ev.message || '模型调用失败');
      }
    });
  } catch (err) {
    if (typing) typing.remove();
    if (!gotMessage) appendNotice('⚠️ ' + (err.message || '发送失败'), 'error');
    toast(err.message || '发送失败，请检查模型设置', 'error', 5000);
  } finally {
    if (typing) typing.remove();
    state.streaming = false;
    el.btnSend.disabled = false;
    el.input.focus();
  }
}

/* 读取后端 SSE 事件流 */
async function consumeSSE(res, handleEvent) {
  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx = buffer.indexOf('\n\n');
    while (idx !== -1) {
      const raw = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      for (const line of raw.split('\n')) {
        const trimmed = line.trim();
        if (!trimmed.startsWith('data:')) continue;
        const payload = trimmed.slice(5).trim();
        if (!payload) continue;
        let ev;
        try {
          ev = JSON.parse(payload);
        } catch (_) {
          continue;
        }
        handleEvent(ev);
      }
      idx = buffer.indexOf('\n\n');
    }
  }
}

/* 重新生成最后一条回复 */
async function regenerate() {
  if (state.streaming || !state.character) return;
  const rows = Array.from(el.messages.querySelectorAll('.msg'));
  let lastUser = -1;
  rows.forEach((row, index) => {
    if (row.classList.contains('user')) lastUser = index;
  });
  if (lastUser === -1) return;

  rows.slice(lastUser + 1).forEach((row) => row.remove());

  state.streaming = true;
  el.btnSend.disabled = true;
  let typing = showTyping();

  try {
    const res = await fetch(`/api/characters/${state.character.id}/regenerate`, {
      method: 'POST',
    });
    if (!res.ok) {
      let msg = `请求失败（${res.status}）`;
      try {
        const data = await res.json();
        if (data.detail) msg = data.detail;
      } catch (_) { /* ignore */ }
      throw new Error(msg);
    }

    await consumeSSE(res, (ev) => {
      if (ev.type === 'typing') {
        if (!typing) typing = showTyping();
      } else if (ev.type === 'message') {
        if (typing) {
          typing.remove();
          typing = null;
        }
        appendMessage('assistant', ev.text || '', ev.mid);
        resetIdle();
      } else if (ev.type === 'audio') {
        attachAudioByMid(ev.mid, ev.audio);
      } else if (ev.type === 'meta') {
        showMood(ev.mood);
        if (ev.memory) toast(`记住了：${ev.memory}`, 'memory', 4200);
        if (!el.memoryDrawer.classList.contains('hidden')) refreshMemories();
      } else if (ev.type === 'error') {
        throw new Error(ev.message || '重新生成失败');
      }
    });
  } catch (err) {
    if (typing) typing.remove();
    toast(err.message || '重新生成失败', 'error', 5000);
  } finally {
    if (typing) typing.remove();
    state.streaming = false;
    el.btnSend.disabled = false;
  }
}

/* ---------------- 心情 ---------------- */
let moodTimer = null;
function showMood(mood) {
  if (!mood) return;
  el.moodChip.textContent = mood;
  el.moodChip.classList.remove('hidden');
  clearTimeout(moodTimer);
  moodTimer = setTimeout(() => el.moodChip.classList.add('hidden'), 4500);
}

/* ---------------- 聊天背景 ---------------- */
function applyBackground() {
  const bg = state.settings && state.settings.chat_bg;
  if (bg) {
    el.mainView.style.background =
      `linear-gradient(rgba(11, 9, 18, 0.68), rgba(11, 9, 18, 0.86)), url("/backgrounds/${bg}") center / cover no-repeat`;
  } else {
    el.mainView.style.background = '';
  }
}

function renderBgPreview() {
  const bg = state.settings && state.settings.chat_bg;
  if (bg) {
    el.bgPreview.style.backgroundImage = `url("/backgrounds/${bg}")`;
    el.bgPreview.textContent = '';
  } else {
    el.bgPreview.style.backgroundImage = '';
    el.bgPreview.innerHTML = '<span>默认渐变背景</span>';
  }
}

async function uploadBackground(file) {
  if (file.size > 5 * 1024 * 1024) {
    toast('背景图不能超过 5MB', 'error');
    return;
  }
  const form = new FormData();
  form.append('file', file);
  try {
    const data = await api('/api/background', { method: 'POST', body: form });
    state.settings.chat_bg = data.chat_bg;
    applyBackground();
    renderBgPreview();
    toast('聊天背景已更换');
  } catch (err) {
    toast(err.message || '上传失败', 'error');
  }
}

async function resetBackground() {
  try {
    await api('/api/background', { method: 'DELETE' });
    state.settings.chat_bg = '';
    applyBackground();
    renderBgPreview();
    toast('已恢复默认背景');
  } catch (err) {
    toast(err.message || '操作失败', 'error');
  }
}

/* ---------------- 语音条 ---------------- */
let voiceAudio = null;
let voiceBtn = null;
let previewAudio = null;

function setVoicePlaying(btn, playing) {
  if (!btn) return;
  btn.classList.toggle('playing', playing);
  const icon = btn.querySelector('.voice-icon');
  if (icon) icon.textContent = playing ? '❚❚' : '▶';
}

function stopVoice() {
  if (voiceAudio) {
    voiceAudio.pause();
    voiceAudio = null;
  }
  if (voiceBtn) {
    setVoicePlaying(voiceBtn, false);
    voiceBtn = null;
  }
}

function playVoice(btn) {
  const name = btn.dataset.audio;
  if (!name) return;
  if (voiceBtn === btn && voiceAudio && !voiceAudio.paused) {
    stopVoice();
    return;
  }
  stopVoice();
  const audio = new Audio('/audio/' + name);
  voiceAudio = audio;
  voiceBtn = btn;
  setVoicePlaying(btn, true);
  audio.addEventListener('ended', () => {
    if (voiceAudio === audio) stopVoice();
  });
  audio.addEventListener('error', () => {
    if (voiceAudio === audio) stopVoice();
    toast('语音加载失败', 'error', 3000);
  });
  audio.play().catch(() => stopVoice());
}

function attachAudio(row, name) {
  if (!row || !name) return;
  const bubble = row.querySelector('.bubble');
  if (!bubble) return;
  let btn = bubble.querySelector('.voice-play');
  if (!btn) {
    btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'voice-play';
    btn.innerHTML = '<span class="voice-icon">▶</span><span class="voice-label">语音</span>';
    btn.addEventListener('click', () => playVoice(btn));
    bubble.appendChild(btn);
  }
  btn.dataset.audio = name;
  scrollBottom();
}

function attachAudioByMid(mid, name) {
  if (!mid || !name) return;
  const row = el.messages.querySelector(`.msg[data-mid="${mid}"]`);
  attachAudio(row, name);
}

function stopPreviewTts() {
  if (previewAudio) {
    previewAudio.pause();
    previewAudio = null;
  }
  el.btnTtsStop.classList.add('hidden');
}

async function previewTts() {
  stopPreviewTts();
  el.btnTtsPreview.disabled = true;
  try {
    const data = await api('/api/tts/preview', { method: 'POST', body: { text: '' } });
    const audio = new Audio('/audio/' + data.audio);
    previewAudio = audio;
    el.btnTtsStop.classList.remove('hidden');
    audio.addEventListener('ended', stopPreviewTts);
    audio.play().catch(() => stopPreviewTts());
  } catch (err) {
    toast(err.message || '试听失败', 'error', 5000);
  } finally {
    el.btnTtsPreview.disabled = false;
  }
}

/* ---------------- 头像裁剪 ---------------- */
let cropResolve = null;
let cropImg = null;
let cropBase = 1;
let cropZoomValue = 1;
let cropX = 0;
let cropY = 0;
let cropDrag = null;

function cropSize() {
  return el.cropCanvas.width;
}

function cropDims() {
  const s = cropSize();
  return {
    s,
    w: cropImg.width * cropBase * cropZoomValue,
    h: cropImg.height * cropBase * cropZoomValue,
  };
}

function drawCrop() {
  if (!cropImg) return;
  const { s, w, h } = cropDims();
  cropX = Math.min(0, Math.max(s - w, cropX));
  cropY = Math.min(0, Math.max(s - h, cropY));
  const ctx = el.cropCanvas.getContext('2d');
  ctx.clearRect(0, 0, s, s);
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(cropImg, cropX, cropY, w, h);
}

function setCropZoom(value, anchor = null) {
  const { s, w, h } = cropDims();
  const point = anchor || { x: s / 2, y: s / 2 };
  const rx = (point.x - cropX) / w;
  const ry = (point.y - cropY) / h;
  cropZoomValue = value;
  const dims = cropDims();
  cropX = point.x - rx * dims.w;
  cropY = point.y - ry * dims.h;
  drawCrop();
}

function openCrop(file) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      cropImg = img;
      const s = cropSize();
      cropBase = Math.max(s / img.width, s / img.height);
      cropZoomValue = 1;
      cropX = (s - img.width * cropBase) / 2;
      cropY = (s - img.height * cropBase) / 2;
      el.cropZoom.value = '1';
      el.cropOverlay.classList.remove('hidden');
      drawCrop();
      URL.revokeObjectURL(url);
      cropResolve = resolve;
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      resolve(null);
    };
    img.src = url;
  });
}

function closeCrop(file) {
  el.cropOverlay.classList.add('hidden');
  cropImg = null;
  if (cropResolve) {
    cropResolve(file);
    cropResolve = null;
  }
}

function confirmCrop() {
  if (!cropImg) {
    closeCrop(null);
    return;
  }
  const { w, h } = cropDims();
  const out = document.createElement('canvas');
  out.width = 640;
  out.height = 640;
  const ctx = out.getContext('2d');
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(cropImg, cropX, cropY, w, h);
  out.toBlob((blob) => {
    if (!blob) {
      closeCrop(null);
      return;
    }
    closeCrop(new File([blob], 'avatar.png', { type: 'image/png' }));
  }, 'image/png');
}

function bindCropEvents() {
  el.cropZoom.addEventListener('input', () => setCropZoom(parseFloat(el.cropZoom.value)));
  el.cropConfirm.addEventListener('click', confirmCrop);
  el.cropCancel.addEventListener('click', () => closeCrop(null));
  el.cropClose.addEventListener('click', () => closeCrop(null));
  el.cropOverlay.addEventListener('mousedown', (ev) => {
    if (ev.target === el.cropOverlay) closeCrop(null);
  });
  const canvas = el.cropCanvas;
  canvas.addEventListener('pointerdown', (ev) => {
    if (!cropImg) return;
    cropDrag = { x: ev.clientX, y: ev.clientY, ox: cropX, oy: cropY };
    canvas.setPointerCapture(ev.pointerId);
  });
  canvas.addEventListener('pointermove', (ev) => {
    if (!cropDrag) return;
    const rect = canvas.getBoundingClientRect();
    const k = cropSize() / rect.width;
    cropX = cropDrag.ox + (ev.clientX - cropDrag.x) * k;
    cropY = cropDrag.oy + (ev.clientY - cropDrag.y) * k;
    drawCrop();
  });
  const endDrag = (ev) => {
    if (!cropDrag) return;
    cropDrag = null;
    try { canvas.releasePointerCapture(ev.pointerId); } catch (_) { /* ignore */ }
  };
  canvas.addEventListener('pointerup', endDrag);
  canvas.addEventListener('pointercancel', endDrag);
  canvas.addEventListener('wheel', (ev) => {
    if (!cropImg) return;
    ev.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const anchor = {
      x: (ev.clientX - rect.left) * (cropSize() / rect.width),
      y: (ev.clientY - rect.top) * (cropSize() / rect.height),
    };
    const next = Math.min(3, Math.max(1, cropZoomValue - ev.deltaY * 0.0015));
    el.cropZoom.value = String(next);
    setCropZoom(next, anchor);
  }, { passive: false });
}

async function uploadAvatar(file) {
  if (file.size > 5 * 1024 * 1024) {
    toast('头像不能超过 5MB', 'error');
    return;
  }
  const form = new FormData();
  form.append('avatar', file);
  try {
    const data = await api('/api/character/avatar', { method: 'POST', body: form });
    state.character = data.character;
    renderCharCard();
    renderHeader();
    toast('头像已更换');
  } catch (err) {
    toast(err.message || '上传失败', 'error');
  }
}

/* ---------------- 设置弹窗 ---------------- */
async function loadSettings() {
  state.settings = await api('/api/settings');
}

function toggleProviderGroups() {
  const isOllama = el.setProvider.value === 'ollama';
  el.openaiGroup.classList.toggle('hidden', isOllama);
  el.ollamaGroup.classList.toggle('hidden', !isOllama);
}

function openSettingsModal() {
  const s = state.settings || {};
  el.setProvider.value = s.provider || 'openai';
  el.setApiBase.value = s.api_base || '';
  el.setModel.value = s.model || '';
  el.setApiKey.value = '';
  el.setApiKey.placeholder = s.has_api_key ? '已保存，留空则不修改' : 'sk-...';
  el.setClearKey.checked = false;
  el.setOllamaBase.value = s.ollama_base || '';
  el.setOllamaModel.value = s.ollama_model || '';
  el.setTemperature.value = s.temperature || '0.9';
  el.setProactive.checked = s.proactive_enabled !== '0';
  el.setNotify.checked = notifyEnabled();
  const char = state.character || {};
  el.setCharName.value = char.name || '';
  el.setCharPersona.value = char.persona || '';
  el.setCharGreeting.value = char.greeting || '';
  el.setTtsEnabled.checked = s.tts_enabled === '1';
  el.setTtsKey.value = '';
  el.setTtsKey.placeholder = s.has_tts_key ? '已保存，留空则不修改' : 'MiniMax API Key';
  el.setClearTtsKey.checked = false;
  el.setTtsRegion.value = s.tts_region || 'cn';
  el.setTtsVoice.value = s.tts_voice || 'female-shaonv';
  setAvatar(el.setAvatarPreview, state.character);
  renderBgPreview();
  toggleProviderGroups();
  el.settingsModal.classList.remove('hidden');
}

async function saveSettings(event) {
  event.preventDefault();
  const payload = {
    provider: el.setProvider.value,
    api_base: el.setApiBase.value.trim(),
    model: el.setModel.value.trim(),
    ollama_base: el.setOllamaBase.value.trim(),
    ollama_model: el.setOllamaModel.value.trim(),
    temperature: el.setTemperature.value,
    proactive_enabled: el.setProactive.checked ? '1' : '0',
    clear_api_key: el.setClearKey.checked,
    tts_enabled: el.setTtsEnabled.checked ? '1' : '0',
    tts_region: el.setTtsRegion.value,
    tts_voice: el.setTtsVoice.value,
    tts_key: el.setTtsKey.value.trim(),
    clear_tts_key: el.setClearTtsKey.checked,
  };
  const key = el.setApiKey.value.trim();
  if (key) payload.api_key = key;

  try {
    await api('/api/settings', { method: 'PUT', body: payload });
    if (state.character) {
      const data = await api(`/api/characters/${state.character.id}/profile`, {
        method: 'PUT',
        body: {
          name: el.setCharName.value.trim(),
          persona: el.setCharPersona.value.trim(),
          greeting: el.setCharGreeting.value.trim(),
        },
      });
      state.character = data.character;
      renderHeader();
      renderCharCard();
    }
    await loadSettings();
    el.settingsModal.classList.add('hidden');
    resetIdle();

    const notifyOn = el.setNotify.checked;
    localStorage.setItem('l_notify', notifyOn ? '1' : '0');
    if (notifyOn) {
      ensureAudioCtx();
      const perm = await ensureNotifyPermission();
      if (perm === 'denied') {
        toast('浏览器拒绝了通知权限，可在地址栏左侧重新允许', 'error', 5000);
      } else if (perm === 'granted') {
        toast('设置已保存，新消息会弹出通知和提示音');
        return;
      }
    }
    toast('设置已保存');
  } catch (err) {
    toast(err.message || '保存失败', 'error');
  }
}

/* ---------------- 记忆抽屉 ---------------- */
async function refreshMemories() {
  if (!state.character) return;
  const cid = state.character.id;
  try {
    const data = await api(`/api/characters/${cid}/memories`);
    el.memoryList.innerHTML = '';
    if (!data.memories || !data.memories.length) {
      const empty = document.createElement('div');
      empty.className = 'memory-empty';
      empty.textContent = 'L 还什么都没记住呢。\n多聊聊你的事，他会慢慢记住的。';
      empty.style.whiteSpace = 'pre-line';
      el.memoryList.appendChild(empty);
      return;
    }
    for (const mem of data.memories) {
      const item = document.createElement('div');
      item.className = 'memory-item';
      const text = document.createElement('div');
      text.className = 'mem-text';
      text.textContent = mem.content;
      const del = document.createElement('button');
      del.className = 'mem-del';
      del.type = 'button';
      del.textContent = '✕';
      del.title = '删除这条记忆';
      del.addEventListener('click', async () => {
        try {
          await api(`/api/characters/${cid}/memories/${mem.id}`, { method: 'DELETE' });
          refreshMemories();
        } catch (err) {
          toast(err.message || '删除失败', 'error');
        }
      });
      item.append(text, del);
      el.memoryList.appendChild(item);
    }
  } catch (err) {
    toast(err.message || '加载记忆失败', 'error');
  }
}

function openMemoryDrawer() {
  el.overlay.classList.remove('hidden');
  el.memoryDrawer.classList.remove('hidden');
  refreshMemories();
}

function closeMemoryDrawer() {
  el.overlay.classList.add('hidden');
  el.memoryDrawer.classList.add('hidden');
}

/* ---------------- 输入与清空 ---------------- */
function autoResize() {
  el.input.style.height = 'auto';
  el.input.style.height = Math.min(el.input.scrollHeight, 140) + 'px';
}

async function clearChat() {
  if (!state.character) return;
  if (!confirm('清空聊天记录吗？（长期记忆会保留）')) return;
  try {
    await api(`/api/characters/${state.character.id}/messages`, { method: 'DELETE' });
    el.messages.innerHTML = '';
    appendNotice('聊天记录已清空，重新开始吧～');
    toast('聊天记录已清空');
  } catch (err) {
    toast(err.message || '清空失败', 'error');
  }
}

/* ---------------- 新消息提醒 ---------------- */
const notifyState = { unread: 0, ctx: null };

function notifyEnabled() {
  return localStorage.getItem('l_notify') !== '0';
}

function updateTitleIndicator() {
  document.title = notifyState.unread > 0 ? `(${notifyState.unread}) L · 新消息` : 'L';
  if (el.headerAvatar) el.headerAvatar.classList.toggle('unread', notifyState.unread > 0);
}

function ensureAudioCtx() {
  if (!notifyState.ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (AC) notifyState.ctx = new AC();
  }
  if (notifyState.ctx && notifyState.ctx.state === 'suspended') {
    notifyState.ctx.resume().catch(() => {});
  }
  return notifyState.ctx;
}

function notifyBeep(force = false) {
  if (!force && !notifyEnabled()) return;
  const ctx = ensureAudioCtx();
  if (!ctx) return;

  const now = ctx.currentTime;
  const master = ctx.createGain();
  master.gain.value = 0.85;

  // 低通滤掉刺耳高频，听感更柔和
  const lp = ctx.createBiquadFilter();
  lp.type = 'lowpass';
  lp.frequency.value = 3800;
  lp.Q.value = 0.6;
  master.connect(lp).connect(ctx.destination);

  // 两声柔和的风铃音：D6 → A5，模拟真实琴弦的泛音与自然衰减
  const notes = [
    { f: 1174.66, at: 0.0, level: 0.095 },
    { f: 880.0, at: 0.14, level: 0.08 },
  ];
  const partials = [
    { ratio: 1, gain: 1, decay: 1 },
    { ratio: 2, gain: 0.26, decay: 0.62 },
    { ratio: 2.76, gain: 0.11, decay: 0.42 },
  ];

  notes.forEach(({ f, at, level }) => {
    const start = now + at;
    partials.forEach(({ ratio, gain, decay }) => {
      const freq = f * ratio;
      if (freq > 16000) return;
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, start);
      // 极轻微下滑，避免电子味
      osc.frequency.exponentialRampToValueAtTime(freq * 0.998, start + 0.9 * decay);
      env.gain.setValueAtTime(0.0001, start);
      env.gain.exponentialRampToValueAtTime(level * gain, start + 0.012);
      env.gain.exponentialRampToValueAtTime(0.0001, start + 0.85 * decay + 0.15);
      osc.connect(env).connect(master);
      osc.start(start);
      osc.stop(start + 1.05 * decay + 0.2);
    });
  });
}

async function ensureNotifyPermission() {
  if (!('Notification' in window)) return 'unsupported';
  if (Notification.permission === 'granted' || Notification.permission === 'denied') {
    return Notification.permission;
  }
  try {
    return await Notification.requestPermission();
  } catch (_) {
    return Notification.permission;
  }
}

function showDesktopNotification(body) {
  if (!notifyEnabled()) return;
  if (!('Notification' in window) || Notification.permission !== 'granted') return;
  try {
    const name = state.character ? state.character.name : 'L';
    const n = new Notification(`${name} 想你了`, {
      body,
      icon: '/static/icon-192.png',
      badge: '/static/icon-192.png',
      tag: 'l-new-message',
      renotify: true,
      silent: true,
    });
    n.onclick = () => {
      window.focus();
      n.close();
      clearUnread(true);
    };
  } catch (_) { /* ignore */ }
}

function previewNotifySound() {
  const ctx = ensureAudioCtx();
  if (!ctx) {
    toast('当前浏览器不支持提示音', 'error');
    return;
  }
  if (ctx.state === 'suspended') {
    ctx.resume().then(() => notifyBeep(true)).catch(() => notifyBeep(true));
  } else {
    notifyBeep(true);
  }
}

function markUnread(count) {
  notifyState.unread += count;
  updateTitleIndicator();
}

function clearUnread(showTip = false) {
  if (!notifyState.unread) return;
  const count = notifyState.unread;
  notifyState.unread = 0;
  updateTitleIndicator();
  if (showTip) toast(`你离开的时候，L 给你发了 ${count} 条新消息`);
}

/* ---------------- 主动消息 ---------------- */
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let idleTimer = null;
let idleCount = 0;
// 主动消息节奏：4 分钟后第一条，之后按 8 / 20 / 30 分钟递增，最多 5 条
const IDLE_STEPS = [4 * 60 * 1000, 8 * 60 * 1000, 20 * 60 * 1000, 30 * 60 * 1000];
const IDLE_MAX = 5;

function nextIdleDelay() {
  return IDLE_STEPS[Math.min(idleCount, IDLE_STEPS.length - 1)];
}

function scheduleIdle(delay) {
  clearTimeout(idleTimer);
  if (!state.settings || state.settings.proactive_enabled === '0') return;
  if (idleCount >= IDLE_MAX) return;
  idleTimer = setTimeout(runProactive, delay === undefined ? nextIdleDelay() : delay);
}

function resetIdle() {
  idleCount = 0;
  scheduleIdle();
}

async function runProactive() {
  if (!state.character) return;
  if (state.streaming || el.input.value.trim()) {
    scheduleIdle(60 * 1000);
    return;
  }

  const typing = showTyping();
  try {
    const data = await api(`/api/characters/${state.character.id}/proactive`, { method: 'POST' });
    typing.remove();
    if (state.streaming) {
      scheduleIdle();
      return;
    }
    const list = data.messages || [];
    if (!list.length) {
      scheduleIdle(nextIdleDelay());
      return;
    }
    const last = list[list.length - 1];
    const away = document.hidden || !document.hasFocus();
    for (const msg of list) {
      appendMessage('assistant', msg.text, msg.mid, null, null, msg.audio);
      await sleep(700);
    }
    idleCount += 1;

    // 用户不在当前页面：弹通知 + 提示音 + 标题未读数
    if (away) {
      markUnread(list.length);
      notifyBeep();
      showDesktopNotification(last.text);
    } else {
      toast('L 主动来找你了', 'memory');
    }
  } catch (_) {
    typing.remove();
  }
  scheduleIdle();
}

/* ---------------- 事件绑定 ---------------- */
function bindEvents() {
  $('btnSettings').addEventListener('click', openSettingsModal);
  el.headerAvatar.addEventListener('click', openSettingsModal);
  $('btnMemories').addEventListener('click', openMemoryDrawer);
  $('btnCloseMemories').addEventListener('click', closeMemoryDrawer);
  $('btnClear').addEventListener('click', clearChat);
  $('btnResetBg').addEventListener('click', resetBackground);

  el.overlay.addEventListener('click', closeMemoryDrawer);

  el.settingsForm.addEventListener('submit', saveSettings);
  el.setProvider.addEventListener('change', toggleProviderGroups);
  $('btnTestNotify').addEventListener('click', previewNotifySound);

  el.btnCancelQuote.addEventListener('click', clearQuote);
  el.btnTtsPreview.addEventListener('click', previewTts);
  el.btnTtsStop.addEventListener('click', stopPreviewTts);
  bindCropEvents();
  setAuthMode('login');
  el.authForm.addEventListener('submit', submitAuth);
  el.authTabs.querySelectorAll('.auth-tab').forEach((btn) => {
    btn.addEventListener('click', () => setAuthMode(btn.dataset.mode));
  });
  el.sideUser.addEventListener('click', openProfile);
  el.btnSaveProfile.addEventListener('click', saveProfile);
  el.btnChangePw.addEventListener('click', changePassword);
  el.btnLogout.addEventListener('click', logout);
  el.btnCopyUid.addEventListener('click', copyUid);
  el.userAvatarInput.addEventListener('change', async () => {
    const file = el.userAvatarInput.files && el.userAvatarInput.files[0];
    el.userAvatarInput.value = '';
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      toast('头像不能超过 5MB', 'error');
      return;
    }
    const cropped = await openCrop(file);
    if (cropped) uploadUserAvatar(cropped);
  });
  document.addEventListener('click', closeMessageMenu);
  document.addEventListener('scroll', closeMessageMenu, true);
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') closeMessageMenu();
  });

  el.setAvatarInput.addEventListener('change', async () => {
    const file = el.setAvatarInput.files && el.setAvatarInput.files[0];
    el.setAvatarInput.value = '';
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      toast('头像不能超过 5MB', 'error');
      return;
    }
    const cropped = await openCrop(file);
    if (cropped) uploadAvatar(cropped);
  });

  el.setBgInput.addEventListener('change', () => {
    const file = el.setBgInput.files && el.setBgInput.files[0];
    if (file) uploadBackground(file);
    el.setBgInput.value = '';
  });

  document.querySelectorAll('[data-close]').forEach((btn) => {
    btn.addEventListener('click', () => {
      $(btn.dataset.close).classList.add('hidden');
    });
  });

  document.querySelectorAll('.modal').forEach((modal) => {
    modal.addEventListener('click', (e) => {
      if (e.target === modal) modal.classList.add('hidden');
    });
  });

  $('btnClearMemories').addEventListener('click', async () => {
    if (!state.character) return;
    if (!confirm('确定清空 L 的全部长期记忆吗？')) return;
    try {
      await api(`/api/characters/${state.character.id}/memories`, { method: 'DELETE' });
      refreshMemories();
      toast('记忆已清空');
    } catch (err) {
      toast(err.message || '清空失败', 'error');
    }
  });

  el.composer.addEventListener('submit', (e) => {
    e.preventDefault();
    sendMessage();
  });

  el.input.addEventListener('input', autoResize);
  el.input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      sendMessage();
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      el.settingsModal.classList.add('hidden');
      closeMemoryDrawer();
    }
  });

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
      resetIdle();
      if (notifyState.unread > 0) {
        loadMessages();
        clearUnread(true);
      }
    }
  });

  window.addEventListener('focus', () => {
    if (notifyState.unread > 0) {
      loadMessages();
      clearUnread(true);
    }
  });

  // 首次交互时解锁音频上下文，保证提示音能播放
  document.addEventListener('pointerdown', () => {
    if (notifyEnabled()) ensureAudioCtx();
  }, { once: true });
}

/* ---------------- 账号登录 / 个人主页 ---------------- */
let authMode = 'login';

function showAuthGate() {
  if (!el.loginGate) return;
  el.loginGate.classList.remove('hidden');
  if (el.authUsername) el.authUsername.focus();
}

function hideAuthGate() {
  if (el.loginGate) el.loginGate.classList.add('hidden');
}

function setAuthMode(mode) {
  authMode = mode;
  el.authTabs.querySelectorAll('.auth-tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.mode === mode);
  });
  el.authNickname.classList.toggle('hidden', mode !== 'register');
  el.authPassword.autocomplete = mode === 'register' ? 'new-password' : 'current-password';
  el.authSubmit.textContent = mode === 'register' ? '注册并进入' : '登录';
  el.authHint.textContent = '';
}

async function checkAuth() {
  try {
    const data = await api('/api/auth');
    state.user = data.user || null;
    if (!data.ok || !state.user) {
      showAuthGate();
      return false;
    }
  } catch (_) {
    showAuthGate();
    return false;
  }
  hideAuthGate();
  renderUserChip();
  return true;
}

async function submitAuth(event) {
  event.preventDefault();
  const username = el.authUsername.value.trim();
  const password = el.authPassword.value;
  if (!username || !password) {
    el.authHint.textContent = '请填写用户名和密码';
    return;
  }
  const payload = { username, password };
  if (authMode === 'register') payload.nickname = el.authNickname.value.trim();
  el.authHint.textContent = '';
  try {
    const res = await fetch(authMode === 'register' ? '/api/register' : '/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      let msg = authMode === 'register' ? '注册失败' : '用户名或密码错误';
      try {
        const data = await res.json();
        if (typeof data.detail === 'string') msg = data.detail;
      } catch (_) { /* ignore */ }
      el.authHint.textContent = msg;
      return;
    }
    window.location.reload();
  } catch (_) {
    el.authHint.textContent = '网络异常，请稍后重试';
  }
}

function renderUserChip() {
  const u = state.user;
  if (!u) {
    el.sideUser.classList.add('hidden');
    return;
  }
  el.sideUser.classList.remove('hidden');
  el.sideUserAvatar.innerHTML = '';
  if (u.avatar) {
    const img = document.createElement('img');
    img.src = '/media/' + u.avatar;
    img.alt = u.nickname || u.username;
    el.sideUserAvatar.appendChild(img);
  } else {
    el.sideUserAvatar.textContent = (u.nickname || u.username || '我').slice(0, 1);
  }
  el.sideUserName.textContent = u.nickname || u.username;
  el.sideUserId.textContent = 'ID ' + u.uid;
  const settingsBtn = $('btnSettings');
  if (settingsBtn) settingsBtn.classList.toggle('hidden', !u.is_admin);
}

function renderProfileAvatar() {
  const u = state.user || {};
  el.profileAvatar.innerHTML = '';
  if (u.avatar) {
    const img = document.createElement('img');
    img.src = '/media/' + u.avatar;
    img.alt = u.nickname || u.username || '';
    el.profileAvatar.appendChild(img);
  } else {
    el.profileAvatar.textContent = (u.nickname || u.username || '我').slice(0, 1);
  }
}

function openProfile() {
  const u = state.user;
  if (!u) return;
  el.profileNick.textContent = u.nickname || u.username;
  el.profileBadge.classList.toggle('hidden', !u.is_admin);
  el.profileUid.textContent = u.uid;
  el.profileDate.textContent = '注册于 ' + String(u.created_at || '').slice(0, 10);
  el.profileNickInput.value = u.nickname || '';
  el.profileCall.value = u.call_name || '';
  el.profileGender.value = u.gender || '';
  el.profileAge.value = u.age || '';
  el.pwOld.value = '';
  el.pwNew.value = '';
  renderProfileAvatar();
  el.profileModal.classList.remove('hidden');
}

async function saveProfile() {
  const payload = {
    nickname: el.profileNickInput.value.trim(),
    call_name: el.profileCall.value.trim(),
    gender: el.profileGender.value,
    age: el.profileAge.value.trim(),
  };
  try {
    const data = await api('/api/me', { method: 'PUT', body: payload });
    state.user = data.user;
    renderUserChip();
    openProfile();
    toast('资料已保存');
  } catch (err) {
    toast(err.message || '保存失败', 'error');
  }
}

async function changePassword() {
  if (!el.pwOld.value || !el.pwNew.value) {
    toast('请填写原密码和新密码', 'error');
    return;
  }
  try {
    await api('/api/me/password', {
      method: 'PUT',
      body: { old: el.pwOld.value, new: el.pwNew.value },
    });
    el.pwOld.value = '';
    el.pwNew.value = '';
    toast('密码已修改');
  } catch (err) {
    toast(err.message || '修改失败', 'error');
  }
}

async function logout() {
  try {
    await api('/api/logout', { method: 'POST' });
  } catch (_) { /* ignore */ }
  window.location.reload();
}

async function uploadUserAvatar(file) {
  if (file.size > 5 * 1024 * 1024) {
    toast('头像不能超过 5MB', 'error');
    return;
  }
  const form = new FormData();
  form.append('avatar', file);
  try {
    const data = await api('/api/me/avatar', { method: 'POST', body: form });
    state.user = data.user;
    renderUserChip();
    renderProfileAvatar();
    toast('头像已更换');
  } catch (err) {
    toast(err.message || '上传失败', 'error');
  }
}

async function copyUid() {
  const uid = (state.user && state.user.uid) || '';
  if (!uid) return;
  try {
    await navigator.clipboard.writeText(uid);
    toast('ID 已复制');
  } catch (_) {
    toast('复制失败，请手动选择复制', 'error');
  }
}

/* ---------------- 启动 ---------------- */
async function init() {
  bindEvents();
  updateTitleIndicator();

  const authed = await checkAuth();
  if (!authed) return;

  try {
    await loadSettings();
    applyBackground();
  } catch (err) {
    toast('加载设置失败：' + err.message, 'error');
  }

  try {
    await loadCharacter();
  } catch (err) {
    toast('加载角色失败：' + err.message, 'error');
    return;
  }

  resetIdle();

  if (state.settings && state.settings.provider === 'openai' && !state.settings.has_api_key) {
    setTimeout(() => {
      toast('还没有配置 API Key，点击「设置」开始配置吧', 'memory', 6000);
    }, 800);
  }
}

init();
