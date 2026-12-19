// #/check — главная: ввод текста / скриншота / голоса и запуск проверки.

import { t, getLang } from '../i18n.js';
import { h, icon, toast, errorView, errorMessage, isAbort, pageHead } from '../ui.js';
import { checkMessage, checkVoice } from '../api.js';
import { state, rememberInput } from '../store.js';
import { navigate } from '../router.js';

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const MAX_IMAGE_SIDE = 2000;
const MAX_VOICE_MS = 60000;
const TIP_KEYS = ['tips.1', 'tips.2', 'tips.3', 'tips.4', 'tips.5', 'tips.6'];
const URL_ONLY = /^https?:\/\/\S+$/i;

// Черновик живёт между перерисовками (например, при смене языка).
const draft = { text: '', image: null, previewUrl: null };

function setImage(file) {
  if (draft.previewUrl) URL.revokeObjectURL(draft.previewUrl);
  draft.image = file;
  draft.previewUrl = file ? URL.createObjectURL(file) : null;
}

/* ---------- подготовка изображения: jpg/png до 5 МБ ---------- */
function loadImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('decode')); };
    img.src = url;
  });
}

async function prepareImage(file) {
  const okType = file.type === 'image/jpeg' || file.type === 'image/png';
  if (okType && file.size <= MAX_IMAGE_BYTES) return file;
  if (file.type && !file.type.startsWith('image/')) throw { code: 'image_type' };
  let img;
  try {
    img = await loadImage(file);
  } catch (e) {
    throw { code: 'image_type' };
  }
  const scale = Math.min(1, MAX_IMAGE_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
  canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.85));
  if (!blob) throw { code: 'image_type' };
  if (blob.size > MAX_IMAGE_BYTES) throw { code: 'too_large' };
  const name = (file.name || 'screenshot').replace(/\.[^.]+$/, '') + '.jpg';
  return new File([blob], name, { type: 'image/jpeg' });
}

/* ---------- полноэкранная загрузка «Проверяем…» ---------- */
function showLoading(onCancel) {
  let i = Math.floor(Math.random() * TIP_KEYS.length);
  const tip = h('p', { class: 'loading-tip', 'aria-live': 'polite', text: t(TIP_KEYS[i]) });
  const cancelBtn = h('button', { class: 'btn btn-secondary', type: 'button', onclick: onCancel, text: t('common.cancel') });
  const overlay = h('div', { class: 'loading-overlay', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'loading-title' },
    h('div', { class: 'loading-card' },
      h('div', { class: 'pulse-shield', 'aria-hidden': 'true' }, h('img', { src: 'icons/icon.svg', alt: '', width: 72, height: 72 })),
      h('h2', { id: 'loading-title', text: t('loading.title') }),
      h('p', { class: 'loading-tip-label', text: t('loading.tip_label') }),
      tip,
      cancelBtn));
  document.body.appendChild(overlay);
  document.body.classList.add('overlay-open');
  cancelBtn.focus();
  const timer = setInterval(() => {
    i = (i + 1) % TIP_KEYS.length;
    tip.classList.remove('fade-in');
    void tip.offsetWidth;
    tip.textContent = t(TIP_KEYS[i]);
    tip.classList.add('fade-in');
  }, 2000);
  const onKey = (e) => { if (e.key === 'Escape') onCancel(); };
  document.addEventListener('keydown', onKey);
  return {
    close() {
      clearInterval(timer);
      document.removeEventListener('keydown', onKey);
      overlay.remove();
      document.body.classList.remove('overlay-open');
    }
  };
}

function finePointer() {
  return !!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches);
}

function modKey() {
  return /Mac|iPhone|iPad/.test(navigator.platform || '') ? '⌘' : 'Ctrl';
}

function voiceSupported() {
  return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder && window.isSecureContext);
}

export function render(root, params, ctx) {
  // «Поделиться» (/share-target) при ошибке возвращает на #/check?error=<код>.
  const shareError = /[?&]error=([a-z_0-9]+)/.exec(ctx.path || '');
  if (shareError) {
    history.replaceState(null, '', '#/check');
    const code = shareError[1] === '1' ? 'server_error' : shareError[1];
    setTimeout(() => toast(errorMessage({ code })), 0);
  }

  let controller = null;
  let loading = null;
  let recorder = null;
  let recordTimer = null;
  let recordStarted = 0;

  const textarea = h('textarea', {
    id: 'check-input', class: 'big-input', rows: 7,
    placeholder: t('check.placeholder'),
    oninput: () => { draft.text = textarea.value; hideMessage(); },
    onkeydown: (e) => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); runCheck(); }
    }
  });
  textarea.value = draft.text;

  const fileInput = h('input', {
    type: 'file', accept: 'image/*', class: 'visually-hidden', id: 'check-file', tabindex: '-1',
    onchange: async () => {
      const file = fileInput.files && fileInput.files[0];
      fileInput.value = '';
      if (file) acceptImage(file);
    }
  });

  const preview = h('div', { class: 'preview' });
  const message = h('div', { class: 'check-message' });

  function hideMessage() { message.replaceChildren(); }
  function showError(err, retry) {
    message.replaceChildren(errorView(err, retry || null));
  }

  function renderPreview() {
    preview.replaceChildren();
    if (!draft.previewUrl) return;
    preview.append(h('figure', { class: 'preview-figure' },
      h('img', { src: draft.previewUrl, alt: t('check.preview_alt') }),
      h('button', {
        class: 'preview-remove', type: 'button', 'aria-label': t('check.remove_image'),
        onclick: () => { setImage(null); renderPreview(); }
      }, icon('close'))));
  }

  async function acceptImage(file) {
    try {
      setImage(await prepareImage(file));
      hideMessage();
    } catch (e) {
      showError(e);
    }
    if (ctx.alive()) renderPreview();
  }

  function imageFrom(list) {
    return Array.from(list || []).find((f) => f && f.type && f.type.startsWith('image/')) || null;
  }

  // Ctrl+V со скриншотом (например, после Win+Shift+S) — на любом месте экрана.
  function onDocPaste(e) {
    if (loading || !e.clipboardData) return;
    const file = imageFrom(e.clipboardData.files);
    if (!file) return;
    e.preventDefault();
    acceptImage(file);
  }

  // Перетаскивание файла со скриншотом на экран проверки.
  let dragDepth = 0;
  const hasFiles = (e) => !!(e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files'));
  function onDragEnter(e) {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth += 1;
    screen.classList.add('drag-over');
  }
  function onDragOver(e) {
    if (!hasFiles(e)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
  }
  function onDragLeave() {
    dragDepth = Math.max(0, dragDepth - 1);
    if (!dragDepth) screen.classList.remove('drag-over');
  }
  function onDrop(e) {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    screen.classList.remove('drag-over');
    if (loading) return;
    const files = e.dataTransfer.files;
    const file = imageFrom(files) || (files && files[0]);
    if (file) acceptImage(file);
  }

  async function onPaste() {
    try {
      if (!navigator.clipboard || !navigator.clipboard.readText) throw new Error('unsupported');
      const text = await navigator.clipboard.readText();
      if (!text) { toast(t('check.clipboard_empty')); return; }
      draft.text = draft.text ? `${draft.text}\n${text}` : text;
      textarea.value = draft.text;
      hideMessage();
    } catch (e) {
      toast(finePointer() ? t('check.paste_manual_desktop', { key: `${modKey()}+V` }) : t('check.paste_manual'));
      textarea.focus();
    }
  }

  function onResult(result, sourceText) {
    state.results.set(String(result.check_id), result);
    rememberInput(result.check_id, sourceText || result.extracted_text || '');
    draft.text = '';
    setImage(null);
    navigate(`/result/${encodeURIComponent(result.check_id)}`);
  }

  async function run(request, sourceText, retry) {
    hideMessage();
    controller = new AbortController();
    const own = controller;
    loading = showLoading(() => own.abort());
    try {
      const result = await request(own.signal);
      loading.close();
      loading = null;
      if (ctx.alive()) onResult(result, sourceText);
    } catch (err) {
      if (loading) { loading.close(); loading = null; }
      if (!isAbort(err) && ctx.alive()) showError(err, retry);
    } finally {
      if (controller === own) controller = null;
    }
  }

  function runCheck() {
    const raw = draft.text.trim();
    if (!raw && !draft.image) {
      message.replaceChildren(h('p', { class: 'inline-hint', role: 'alert', text: t('check.empty') }));
      textarea.focus();
      return;
    }
    const isUrl = URL_ONLY.test(raw);
    const payload = {
      text: raw && !isUrl ? raw : undefined,
      url: isUrl ? raw : undefined,
      imageFile: draft.image || undefined,
      lang: getLang()
    };
    run((signal) => checkMessage({ ...payload, signal }), raw, runCheck);
  }

  /* ---------- голос (P2) ---------- */
  const voiceLabel = h('span', { text: t('check.voice') });
  const voiceBtn = h('button', { class: 'tool-btn', type: 'button', onclick: () => toggleRecording() }, icon('mic'), voiceLabel);

  function stopTimer() {
    clearInterval(recordTimer);
    recordTimer = null;
  }

  async function toggleRecording() {
    if (recorder && recorder.state === 'recording') {
      recorder.stop();
      return;
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      toast(t('check.mic_denied'));
      return;
    }
    if (!ctx.alive()) { stream.getTracks().forEach((tr) => tr.stop()); return; }
    const chunks = [];
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    recorder.onstop = () => {
      stopTimer();
      stream.getTracks().forEach((tr) => tr.stop());
      voiceBtn.classList.remove('recording');
      voiceLabel.textContent = t('check.voice');
      const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' });
      recorder = null;
      if (!ctx.alive() || !blob.size) return;
      const retry = () => run((signal) => checkVoice({ audioBlob: blob, lang: getLang(), signal }), '', retry);
      retry();
    };
    recorder.start();
    recordStarted = Date.now();
    voiceBtn.classList.add('recording');
    const tick = () => {
      const sec = Math.floor((Date.now() - recordStarted) / 1000);
      voiceLabel.textContent = t('check.voice_stop', { time: `0:${String(sec).padStart(2, '0')}` });
      if (Date.now() - recordStarted >= MAX_VOICE_MS && recorder && recorder.state === 'recording') recorder.stop();
    };
    tick();
    recordTimer = setInterval(tick, 500);
  }

  const screen = h('div', { class: 'check-screen' },
      pageHead({ title: t('nav.check'), badge: t('check.badge'), badgeIcon: 'bolt', lead: t('check.hint') }),
      h('label', { class: 'field-label', for: 'check-input', text: t('check.field_label') }),
      textarea,
      h('p', { class: 'desktop-hint desktop-only mono', text: `${t('check.shortcut_submit', { key: `${modKey()}+Enter` })} · ${t('check.shortcut_image', { key: `${modKey()}+V` })}` }),
      h('div', { class: 'tool-row' },
        h('button', { class: 'tool-btn', type: 'button', onclick: onPaste }, icon('paste'), h('span', { text: t('check.paste') })),
        h('label', { class: 'tool-btn', for: 'check-file', role: 'button', tabindex: '0',
          onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInput.click(); } } },
        icon('image'), h('span', { text: t('check.screenshot') })),
        voiceSupported() ? voiceBtn : null,
        fileInput),
      preview,
      message,
      h('button', { class: 'btn btn-primary btn-block btn-lg', type: 'button', onclick: runCheck },
        icon('check'), h('span', { text: t('check.button') })),
      h('p', { class: 'fine-print', text: t('check.disclaimer') }),
      h('a', { class: 'pay-link', href: '#/pay' },
        h('span', { class: 'icon-tile' }, icon('card')), h('span', { text: t('check.pay_link') }), icon('chevron', 'icon chevron'))
  );
  root.append(screen);
  renderPreview();

  document.addEventListener('paste', onDocPaste);
  // Слушаем весь документ: файл, брошенный мимо поля, не откроется в браузере вместо приложения.
  const DRAG = { dragenter: onDragEnter, dragover: onDragOver, dragleave: onDragLeave, drop: onDrop };
  Object.entries(DRAG).forEach(([type, fn]) => document.addEventListener(type, fn));

  return () => {
    document.removeEventListener('paste', onDocPaste);
    Object.entries(DRAG).forEach(([type, fn]) => document.removeEventListener(type, fn));
    if (controller) controller.abort();
    if (loading) loading.close();
    if (recorder && recorder.state === 'recording') {
      recorder.onstop = null;
      recorder.stream.getTracks().forEach((tr) => tr.stop());
      recorder.stop();
    }
    stopTimer();
  };
}
