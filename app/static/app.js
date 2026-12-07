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
  btnTts: $('btnTts'),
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
  setUserName: $('setUserName'),
  setUserCall: $('setUserCall'),
  setUserGender: $('setUserGender'),
  setUserAge: $('setUserAge'),
  setAvatarInput: $('setAvatarInput'),
  setAvatarPreview: $('setAvatarPreview'),
  setBgInput: $('setBgInput'),
  bgPreview: $('bgPreview'),
  setVoiceName: $('setVoiceName'),
  setVoiceEnabled: $('setVoiceEnabled'),
  setProactive: $('setProactive'),
};

const state = {
  character: null,
  settings: null,
  streaming: false,
  ttsOn: localStorage.getItem('l_tts') !== '0',
};

/* ---------------- 通用工具 ---------------- */
async function api(path, options = {}) {
  const opts = { ...options };
  if (!(opts.body instanceof FormData)) {
    opts.headers = { ...(opts.headers || {}), 'Content-Type': 'application/json' };
    if (opts.body && typeof opts.body !== 'string') opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, opts);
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
let currentAudio = null;

function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) return '0:00';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

function createVoiceBar(audioName) {
  const bar = document.createElement('div');
  bar.className = 'voice-bar';

  const play = document.createElement('span');
  play.className = 'voice-play';
  play.textContent = '▶';

  const wave = document.createElement('div');
  wave.className = 'voice-wave';
  for (let i = 0; i < 12; i += 1) wave.appendChild(document.createElement('i'));

  const dur = document.createElement('span');
  dur.className = 'voice-dur';
  dur.textContent = '0:00';

  bar.append(play, wave, dur);

  const audio = new Audio('/audio/' + audioName);
  audio.preload = 'metadata';
  bar._audio = audio;
  bar._btn = play;

  audio.addEventListener('loadedmetadata', () => {
    dur.textContent = formatDuration(audio.duration);
  });
  audio.addEventListener('pause', () => {
    bar.classList.remove('playing');
    play.textContent = '▶';
  });
  audio.addEventListener('ended', () => {
    bar.classList.remove('playing');
    play.textContent = '▶';
    audio.currentTime = 0;
  });
  bar.addEventListener('click', () => playVoice(bar));

  return bar;
}

function playVoice(bar) {
  const audio = bar._audio;
  const btn = bar._btn;
  if (!audio) return;
  if (currentAudio && currentAudio !== audio) currentAudio.pause();
  if (!audio.paused) {
    audio.pause();
    return;
  }
  audio.play().then(() => {
    currentAudio = audio;
    bar.classList.add('playing');
    btn.textContent = '⏸';
  }).catch(() => { /* 浏览器可能拦截自动播放，用户再点一次即可 */ });
}

function appendMessage(role, text, audio = null, mid = null) {
  const row = document.createElement('div');
  row.className = 'msg ' + role;
  if (mid) row.dataset.mid = String(mid);
  if (role === 'assistant') {
    row.appendChild(makeAvatar(state.character, 'sm'));
  }
  const body = document.createElement('div');
  body.className = 'msg-body';

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.innerHTML = formatText(text);
  body.appendChild(bubble);

  if (role === 'assistant' && audio) {
    body.appendChild(createVoiceBar(audio));
  }

  row.appendChild(body);
  el.messages.appendChild(row);
  scrollBottom();
  return bubble;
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
  if (!data.messages || !data.messages.length) {
    appendNotice('还没有聊天记录，说句话开始吧～');
    return;
  }
  for (const msg of data.messages) {
    appendMessage(msg.role, msg.content, msg.audio, msg.id);
  }
  scrollBottom();
}

/* ---------------- 发送消息 ---------------- */
async function sendMessage() {
  const text = el.input.value.trim();
  if (!text || state.streaming || !state.character) return;

  el.input.value = '';
  autoResize();
  el.messages.querySelector('.notice')?.remove();
  appendMessage('user', text);
  resetIdle();

  state.streaming = true;
  el.btnSend.disabled = true;
  let typing = showTyping();
  let gotMessage = false;

  try {
    const res = await fetch(`/api/characters/${state.character.id}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) {
      let msg = `请求失败（${res.status}）`;
      try {
        const data = await res.json();
        if (data.detail) msg = data.detail;
      } catch (_) { /* ignore */ }
      throw new Error(msg);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    const handleEvent = (ev) => {
      if (ev.type === 'typing') {
        if (!typing) typing = showTyping();
      } else if (ev.type === 'message') {
        if (typing) {
          typing.remove();
          typing = null;
        }
        appendMessage('assistant', ev.text || '', null, ev.mid);
        gotMessage = true;
        resetIdle();
      } else if (ev.type === 'audio') {
        const row = el.messages.querySelector(`.msg[data-mid="${ev.mid}"]`);
        if (row) {
          const body = row.querySelector('.msg-body');
          if (body && !body.querySelector('.voice-bar')) {
            const bar = createVoiceBar(ev.audio);
            body.appendChild(bar);
            scrollBottom();
            if (ev.last && state.ttsOn) playVoice(bar);
          }
        }
      } else if (ev.type === 'meta') {
        showMood(ev.mood);
        if (ev.memory) toast(`记住了：${ev.memory}`, 'memory', 4200);
        if (!el.memoryDrawer.classList.contains('hidden')) refreshMemories();
      } else if (ev.type === 'error') {
        throw new Error(ev.message || '模型调用失败');
      }
    };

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

/* ---------------- 语音自动播放 ---------------- */
function applyTtsButton() {
  el.btnTts.classList.toggle('active', state.ttsOn);
  el.btnTts.title = state.ttsOn ? '语音自动播放：开' : '语音自动播放：关';
  el.btnTts.textContent = state.ttsOn ? '🔊' : '🔈';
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

/* ---------------- 头像 ---------------- */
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
  el.setUserName.value = s.user_name || '';
  el.setUserCall.value = s.user_call || '';
  el.setUserGender.value = s.user_gender || '';
  el.setUserAge.value = s.user_age || '';
  el.setVoiceName.value = s.voice_name || 'zh-CN-YunxiNeural';
  el.setVoiceEnabled.checked = s.voice_enabled !== '0';
  el.setProactive.checked = s.proactive_enabled !== '0';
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
    user_name: el.setUserName.value.trim(),
    user_call: el.setUserCall.value.trim(),
    user_gender: el.setUserGender.value,
    user_age: el.setUserAge.value.trim(),
    voice_name: el.setVoiceName.value,
    voice_enabled: el.setVoiceEnabled.checked ? '1' : '0',
    proactive_enabled: el.setProactive.checked ? '1' : '0',
    clear_api_key: el.setClearKey.checked,
  };
  const key = el.setApiKey.value.trim();
  if (key) payload.api_key = key;

  try {
    await api('/api/settings', { method: 'PUT', body: payload });
    await loadSettings();
    el.settingsModal.classList.add('hidden');
    resetIdle();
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

/* ---------------- 主动消息 ---------------- */
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let idleTimer = null;
let idleCount = 0;
const IDLE_FIRST = 4 * 60 * 1000;
const IDLE_NEXT = 8 * 60 * 1000;

function scheduleIdle(delay) {
  clearTimeout(idleTimer);
  if (!state.settings || state.settings.proactive_enabled === '0') return;
  idleTimer = setTimeout(runProactive, delay === undefined
    ? (idleCount > 0 ? IDLE_NEXT : IDLE_FIRST)
    : delay);
}

function resetIdle() {
  idleCount = 0;
  scheduleIdle();
}

async function runProactive() {
  if (!state.character) return;
  if (state.streaming || document.hidden || el.input.value.trim()) {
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
      scheduleIdle(IDLE_NEXT);
      return;
    }
    const last = list[list.length - 1];
    for (const msg of list) {
      appendMessage('assistant', msg.text, msg.audio, msg.mid);
      if (msg.audio && state.ttsOn && msg === last) {
        const row = el.messages.querySelector(`.msg[data-mid="${msg.mid}"]`);
        const bar = row && row.querySelector('.voice-bar');
        if (bar) playVoice(bar);
      }
      await sleep(700);
    }
    idleCount += 1;
  } catch (_) {
    typing.remove();
  }
  if (idleCount < 2) scheduleIdle();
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

  el.setAvatarInput.addEventListener('change', () => {
    const file = el.setAvatarInput.files && el.setAvatarInput.files[0];
    if (file) uploadAvatar(file);
    el.setAvatarInput.value = '';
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

  el.btnTts.addEventListener('click', () => {
    state.ttsOn = !state.ttsOn;
    localStorage.setItem('l_tts', state.ttsOn ? '1' : '0');
    if (!state.ttsOn && currentAudio) currentAudio.pause();
    applyTtsButton();
    toast(state.ttsOn ? '语音自动播放已开启' : '语音自动播放已关闭');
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
    if (!document.hidden) resetIdle();
  });
}

/* ---------------- 启动 ---------------- */
async function init() {
  bindEvents();
  applyTtsButton();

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
