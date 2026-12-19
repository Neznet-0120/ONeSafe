// Панель IOM (admin.html): вход по паролю, итоги, графики Chart.js, таблицы, выгрузка CSV.

import { initI18n, applyI18n, setLang, getLang, onLangChange, t } from './i18n.js';
import { initTheme, toggleTheme, effectiveTheme, onThemeChange, cssVar } from './theme.js';
import { adminLogin, getAdminStats, downloadAdminCsv, getCountries } from './api.js';
import { h, icon, themeIcon, errorView, loadingView, emptyView, errorMessage, formatDate, formatDayMonth, formatNumber, schemeLabel, channelLabel, toast } from './ui.js';
import { readSession, writeSession } from './store.js';

const TOKEN_KEY = 'onesafe.admin.token';
const main = document.getElementById('admin');
const logoutBtn = document.getElementById('logout');

let stats = null;
let countryNames = {};
let charts = [];

function getToken() { return readSession(TOKEN_KEY, null); }
function setToken(v) {
  if (v) writeSession(TOKEN_KEY, v);
  else { try { sessionStorage.removeItem(TOKEN_KEY); } catch (e) { /* хранилище недоступно */ } }
  logoutBtn.hidden = !v;
}

function destroyCharts() {
  charts.forEach((c) => c.destroy());
  charts = [];
}

/* ---------------- вход ---------------- */
function renderLogin(err) {
  destroyCharts();
  const pass = h('input', { type: 'password', id: 'admin-pass', class: 'input-lg', autocomplete: 'current-password', required: true });
  const msg = h('div', { class: 'submit-msg', 'aria-live': 'polite' }, err ? h('p', { class: 'field-error', role: 'alert', text: errorMessage(err) }) : null);
  const btn = h('button', { class: 'btn btn-primary btn-block btn-lg', type: 'submit', text: t('admin.login') });

  async function submit(e) {
    e.preventDefault();
    if (!pass.value) { pass.focus(); return; }
    btn.disabled = true;
    btn.classList.add('is-loading');
    msg.replaceChildren();
    try {
      const res = await adminLogin(pass.value);
      setToken(res.token);
      loadStats();
    } catch (e2) {
      msg.replaceChildren(h('p', { class: 'field-error', role: 'alert', text: e2.code === 'unauthorized' ? t('admin.wrong_password') : errorMessage(e2) }));
      btn.disabled = false;
      btn.classList.remove('is-loading');
      pass.select();
    }
  }

  main.replaceChildren(h('div', { class: 'login-card' },
    h('img', { src: 'icons/icon.svg', alt: '', width: 64, height: 64 }),
    h('h1', { text: t('admin.title') }),
    h('p', { class: 'muted', text: t('admin.login_lead') }),
    h('form', { class: 'form', onsubmit: submit, novalidate: true },
      h('div', { class: 'field' }, h('label', { for: 'admin-pass', text: t('admin.password') }), pass),
      msg,
      btn)));
  pass.focus();
}

/* ---------------- данные ---------------- */
async function loadCountryNames() {
  try {
    const list = await getCountries(getLang());
    countryNames = Object.fromEntries(list.map((c) => [c.code, `${c.flag || ''} ${c.name}`.trim()]));
  } catch (e) {
    countryNames = {};
  }
}

const countryLabel = (code) => countryNames[code] || code || '—';

async function loadStats() {
  const token = getToken();
  if (!token) { renderLogin(); return; }
  destroyCharts();
  main.replaceChildren(loadingView('admin.loading'));
  try {
    const [data] = await Promise.all([getAdminStats(token), loadCountryNames()]);
    stats = data;
    renderDashboard();
  } catch (err) {
    if (err.code === 'unauthorized') {
      setToken(null);
      renderLogin(err);
      return;
    }
    main.replaceChildren(errorView(err, loadStats));
  }
}

/* ---------------- графики ---------------- */
const PALETTE = ['--chart-1', '--chart-2', '--chart-3', '--chart-4', '--chart-5', '--chart-6'];

function chartBox(titleKey, canvasLabel, height = 280) {
  const canvas = h('canvas', { role: 'img', 'aria-label': canvasLabel });
  const box = h('div', { class: 'chart-box', style: `height:${height}px` }, canvas);
  return { canvas, box, card: h('section', { class: 'panel' }, h('h2', { text: t(titleKey) }), box) };
}

function drawCharts(line, byCountry, byScheme) {
  destroyCharts();
  if (typeof window.Chart !== 'function') {
    [line, byCountry, byScheme].forEach((c) => c.box.replaceChildren(h('p', { class: 'muted', text: t('admin.chart_unavailable') })));
    return;
  }
  const text = cssVar('--text');
  const muted = cssVar('--text-muted');
  const border = cssVar('--border');
  const surface = cssVar('--surface');
  const colors = PALETTE.map(cssVar);
  const Chart = window.Chart;
  Chart.defaults.color = muted;
  Chart.defaults.borderColor = border;
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;

  const legend = { labels: { color: text, boxWidth: 14, padding: 14 } };

  charts.push(new Chart(line.canvas, {
    type: 'line',
    data: {
      labels: stats.daily.map((d) => formatDayMonth(d.date)),
      datasets: [
        { label: t('admin.checks'), data: stats.daily.map((d) => d.checks), borderColor: colors[0], backgroundColor: colors[0], tension: 0.3, pointRadius: 3 },
        { label: t('admin.reports'), data: stats.daily.map((d) => d.reports), borderColor: colors[1], backgroundColor: colors[1], tension: 0.3, pointRadius: 3 }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend },
      scales: {
        x: { grid: { color: border }, ticks: { color: muted } },
        y: { beginAtZero: true, grid: { color: border }, ticks: { color: muted, precision: 0 } }
      }
    }
  }));

  const doughnut = (target, labels, values) => charts.push(new Chart(target.canvas, {
    type: 'doughnut',
    data: { labels, datasets: [{ data: values, backgroundColor: colors.slice(0, values.length), borderColor: surface, borderWidth: 2 }] },
    options: { responsive: true, maintainAspectRatio: false, cutout: '58%', plugins: { legend: { ...legend, position: 'bottom' } } }
  }));
  doughnut(byCountry, stats.by_country.map((c) => countryLabel(c.country)), stats.by_country.map((c) => c.count));
  doughnut(byScheme, stats.by_scheme.map((s) => schemeLabel(s.scheme_type)), stats.by_scheme.map((s) => s.count));
}

/* ---------------- таблицы ---------------- */
function table(headKeys, rows, emptyKey) {
  if (!rows.length) return emptyView(emptyKey);
  return h('div', { class: 'table-wrap' }, h('table', { class: 'data-table' },
    h('thead', null, h('tr', null, headKeys.map((k) => h('th', { scope: 'col', text: t(k) })))),
    h('tbody', null, rows.map((cells) => h('tr', null, cells.map((c) => h('td', null, c)))))));
}

async function downloadCsv(btn) {
  btn.disabled = true;
  try {
    const blob = await downloadAdminCsv(getToken());
    const url = URL.createObjectURL(blob);
    const a = h('a', { href: url, download: `onesafe-reports-${new Date().toISOString().slice(0, 10)}.csv` });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (err) {
    if (err.code === 'unauthorized') { setToken(null); renderLogin(err); return; }
    toast(errorMessage(err));
  } finally {
    btn.disabled = false;
  }
}

function renderDashboard() {
  const s = stats;
  const totals = s.totals || {};
  const daily = Array.isArray(s.daily) ? s.daily : [];
  s.daily = daily;
  s.by_country = Array.isArray(s.by_country) ? s.by_country : [];
  s.by_scheme = Array.isArray(s.by_scheme) ? s.by_scheme : [];
  const top = Array.isArray(s.top_identifiers) ? s.top_identifiers : [];
  const recent = Array.isArray(s.recent_reports) ? s.recent_reports : [];

  const line = chartBox('admin.daily_title', t('admin.daily_title'), 300);
  const byCountry = chartBox('admin.by_country', t('admin.by_country'));
  const byScheme = chartBox('admin.by_scheme', t('admin.by_scheme'));

  const csvBtn = h('button', { class: 'btn btn-secondary', type: 'button' }, icon('download'), h('span', { text: t('admin.csv') }));
  csvBtn.addEventListener('click', () => downloadCsv(csvBtn));

  const kpi = (labelKey, value, emoji) => h('div', { class: 'kpi' },
    h('span', { class: 'kpi-emoji', 'aria-hidden': 'true', text: emoji }),
    h('span', { class: 'kpi-value', text: value }),
    h('span', { class: 'kpi-label', text: t(labelKey) }));

  const share = Number(totals.high_risk_share) || 0;
  main.replaceChildren(h('div', { class: 'dashboard' },
    h('div', { class: 'dash-head' },
      h('h1', { text: t('admin.title') }),
      h('div', { class: 'btn-row' },
        h('button', { class: 'btn btn-ghost', type: 'button', onclick: loadStats, text: t('admin.refresh') }),
        csvBtn)),
    h('div', { class: 'kpi-row' },
      kpi('admin.total_checks', formatNumber(Number(totals.checks) || 0), '🔍'),
      kpi('admin.high_share', `${Math.round(share * 100)}%`, '🔴'),
      kpi('admin.reports_week', formatNumber(Number(totals.reports_week) || 0), '📣')),
    line.card,
    h('div', { class: 'grid-2' }, byCountry.card, byScheme.card),
    h('div', { class: 'grid-2' },
      h('section', { class: 'panel' },
        h('h2', { text: t('admin.top_title') }),
        table(['admin.col_rank', 'admin.col_identifier', 'admin.col_kind', 'admin.col_reports'],
          top.slice(0, 10).map((r, i) => [String(i + 1), h('span', { class: 'mono', text: r.display || '' }), t(`kind.${r.kind}`), formatNumber(Number(r.reports_count) || 0)]),
          'admin.empty')),
      h('section', { class: 'panel' },
        h('h2', { text: t('admin.recent_title') }),
        table(['admin.col_date', 'admin.col_scheme', 'admin.col_country', 'admin.col_channel', 'admin.col_text'],
          recent.slice(0, 10).map((r) => [
            formatDate(r.created_at, true), schemeLabel(r.scheme_type), countryLabel(r.country),
            channelLabel(r.channel), h('span', { class: 'preview-cell', title: r.ad_text_preview || '', text: r.ad_text_preview || '—' })
          ]),
          'admin.empty')))));
  drawCharts(line, byCountry, byScheme);
}

/* ---------------- шапка ---------------- */
function updateHeader() {
  const lang = getLang();
  document.querySelectorAll('.lang-switch [data-lang]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.lang === lang)));
  document.getElementById('theme-toggle').dataset.theme = effectiveTheme();
}

async function boot() {
  initTheme();
  await initI18n();
  applyI18n(document);
  updateHeader();
  document.querySelectorAll('.lang-switch [data-lang]').forEach((b) => b.addEventListener('click', () => setLang(b.dataset.lang)));
  const toggle = document.getElementById('theme-toggle');
  toggle.replaceChildren(themeIcon());
  toggle.addEventListener('click', toggleTheme);
  logoutBtn.addEventListener('click', () => { setToken(null); stats = null; renderLogin(); });

  const banner = document.getElementById('offline-banner');
  const net = () => { banner.hidden = navigator.onLine !== false; };
  window.addEventListener('online', net);
  window.addEventListener('offline', net);
  net();

  onThemeChange(() => {
    updateHeader();
    if (stats && main.querySelector('.dashboard')) renderDashboard();
  });
  onLangChange(async () => {
    updateHeader();
    if (stats && main.querySelector('.dashboard')) {
      await loadCountryNames();
      renderDashboard();
    } else if (!getToken()) {
      renderLogin();
    }
  });

  setToken(getToken());
  if (getToken()) loadStats();
  else renderLogin();
}

boot().catch(() => {
  main.replaceChildren(errorView({ code: 'server_error' }, () => location.reload()));
});
