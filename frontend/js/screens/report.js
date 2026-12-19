// #/report — анонимная жалоба (контракт 4.4). Автозаполнение из результата проверки.

import { t, getLang } from '../i18n.js';
import { h, icon, errorView, isAbort, pageHead } from '../ui.js';
import { createReport } from '../api.js';
import { loadCountries } from '../countries.js';
import { state } from '../store.js';

const SCHEMES = ['prepayment', 'fake_visa', 'fake_agency', 'no_contract', 'other'];
const CHANNELS = ['telegram', 'whatsapp', 'imo', 'sms', 'email', 'other'];
const EMPTY = {
  check_id: null, scheme_type: '', country: '', channel: '',
  phone: '', card: '', username_or_url: '', ad_text: ''
};

let draft = { ...EMPTY };
let thanks = null; // { report_id, message }

function field(id, labelKey, control, { hintKey, required, wide } = {}) {
  const error = h('p', { class: 'field-error', id: `${id}-error`, hidden: true });
  control.id = id;
  control.setAttribute('aria-describedby', `${id}-error${hintKey ? ` ${id}-hint` : ''}`);
  return {
    error,
    node: h('div', { class: wide ? 'field field-wide' : 'field' },
      h('label', { for: id }, t(labelKey), required ? h('span', { class: 'req', 'aria-hidden': 'true' }, ' *') : null),
      control,
      hintKey ? h('p', { class: 'field-hint mono', id: `${id}-hint`, text: t(hintKey) }) : null,
      error)
  };
}

function select(name, options, placeholderKey) {
  const el = h('select', { name },
    h('option', { value: '', text: t(placeholderKey) }),
    options.map((o) => h('option', { value: o.value, text: o.label })));
  el.value = draft[name] || '';
  el.addEventListener('change', () => { draft[name] = el.value; });
  return el;
}

function input(name, attrs) {
  const el = h('input', { name, ...attrs });
  el.value = draft[name] || '';
  el.addEventListener('input', () => { draft[name] = el.value; });
  return el;
}

function renderThanks(root) {
  root.replaceChildren(h('div', { class: 'thanks' },
    h('div', { class: 'thanks-icon', 'aria-hidden': 'true', text: '✅' }),
    h('h1', { text: t('report.thanks') }),
    h('p', { text: thanks.message || t('report.thanks_text') }),
    h('p', { class: 'fine-print', text: t('report.thanks_rating') }),
    h('p', { class: 'muted', text: t('report.report_id', { id: thanks.report_id }) }),
    h('div', { class: 'action-stack' },
      h('a', { class: 'btn btn-primary btn-block', href: '#/check', onclick: () => { thanks = null; }, text: t('report.to_check') }),
      h('button', {
        class: 'btn btn-secondary btn-block', type: 'button',
        onclick: () => { thanks = null; renderForm(root, null); }
      }, t('report.another')))));
}

let currentCtx = null;

function renderForm(root, ctx) {
  if (ctx) currentCtx = ctx;
  const c = currentCtx;

  const scheme = select('scheme_type', SCHEMES.map((v) => ({ value: v, label: t(`scheme.${v}`) })), 'report.choose');
  const channel = select('channel', CHANNELS.map((v) => ({ value: v, label: t(`channel.${v}`) })), 'report.choose');
  const country = h('select', { name: 'country', disabled: true }, h('option', { value: '', text: t('common.loading') }));
  const countryNote = h('div', { class: 'field-note' });
  const phone = input('phone', { type: 'tel', inputmode: 'tel', autocomplete: 'off', placeholder: '+992 90 123 45 67' });
  const card = input('card', { type: 'text', inputmode: 'numeric', autocomplete: 'off', placeholder: '8600 1234 1234 1234', class: 'mono' });
  const link = input('username_or_url', { type: 'text', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder: t('report.link_placeholder') });
  const adText = h('textarea', { name: 'ad_text', rows: 5, placeholder: t('report.ad_text_placeholder') });
  adText.value = draft.ad_text || '';
  adText.addEventListener('input', () => { draft.ad_text = adText.value; });

  const fScheme = field('r-scheme', 'report.scheme', scheme, { required: true });
  const fCountry = field('r-country', 'report.country', country);
  const fChannel = field('r-channel', 'report.channel', channel, { required: true });
  const fPhone = field('r-phone', 'report.phone', phone);
  const fCard = field('r-card', 'report.card', card, { hintKey: 'report.card_hint' });
  const fLink = field('r-link', 'report.link', link);
  const fAd = field('r-ad', 'report.ad_text', adText, { wide: true });
  fCountry.node.append(countryNote);

  const submitMsg = h('div', { class: 'submit-msg field-wide' });
  const submitBtn = h('button', { class: 'btn btn-primary btn-block btn-lg field-wide', type: 'submit' },
    icon('report'), h('span', { text: t('report.submit') }));

  async function fillCountries() {
    country.disabled = true;
    countryNote.replaceChildren();
    try {
      const { data } = await loadCountries(getLang(), c.signal);
      if (!c.alive()) return;
      country.replaceChildren(
        h('option', { value: '', text: t('report.country_none') }),
        ...data.map((x) => h('option', { value: x.code, text: x.name })));
      if (draft.country && !data.some((x) => x.code === draft.country)) {
        country.append(h('option', { value: draft.country, text: draft.country }));
      }
      country.value = draft.country || '';
    } catch (err) {
      if (isAbort(err) || !c.alive()) return;
      country.replaceChildren(h('option', { value: draft.country || '', text: draft.country || t('report.country_none') }));
      countryNote.append(
        h('span', { class: 'field-error', text: t('report.countries_failed') }), ' ',
        h('button', { class: 'link-btn', type: 'button', onclick: fillCountries, text: t('common.retry') }));
    }
    country.disabled = false;
  }
  country.addEventListener('change', () => { draft.country = country.value; });

  function setError(f, key) {
    f.error.hidden = !key;
    f.error.textContent = key ? t(key) : '';
    const control = f.node.querySelector('input, select, textarea');
    if (key) control.setAttribute('aria-invalid', 'true');
    else control.removeAttribute('aria-invalid');
  }

  function validate() {
    const errors = [];
    const check = (f, key) => { setError(f, key); if (key) errors.push(f); };
    check(fScheme, draft.scheme_type ? null : 'report.required');
    check(fChannel, draft.channel ? null : 'report.required');
    const phoneDigits = draft.phone.replace(/\D/g, '');
    check(fPhone, draft.phone.trim() && (phoneDigits.length < 7 || phoneDigits.length > 15 || /[^\d\s+()-]/.test(draft.phone)) ? 'report.phone_invalid' : null);
    const cardDigits = draft.card.replace(/\D/g, '');
    check(fCard, draft.card.trim() && (cardDigits.length < 13 || cardDigits.length > 19 || /[^\d\s-]/.test(draft.card)) ? 'report.card_invalid' : null);
    if (errors.length) errors[0].node.querySelector('input, select, textarea').focus();
    return errors.length === 0;
  }

  function payload() {
    const p = { scheme_type: draft.scheme_type, channel: draft.channel, lang: getLang() };
    if (typeof draft.check_id === 'number') p.check_id = draft.check_id;
    if (draft.country) p.country = draft.country;
    const phoneDigits = draft.phone.replace(/\D/g, '');
    if (phoneDigits) p.phone = (draft.phone.trim().startsWith('+') ? '+' : '') + phoneDigits;
    const cardDigits = draft.card.replace(/\D/g, '');
    if (cardDigits) p.card = cardDigits;
    if (draft.username_or_url.trim()) p.username_or_url = draft.username_or_url.trim();
    if (draft.ad_text.trim()) p.ad_text = draft.ad_text.trim();
    return p;
  }

  async function submit(e) {
    if (e) e.preventDefault();
    submitMsg.replaceChildren();
    if (!validate()) return;
    submitBtn.disabled = true;
    submitBtn.classList.add('is-loading');
    try {
      const res = await createReport(payload(), { signal: c.signal });
      if (!c.alive()) return;
      thanks = { report_id: res.report_id, message: res.message };
      draft = { ...EMPTY };
      renderThanks(root);
      window.scrollTo(0, 0);
    } catch (err) {
      if (isAbort(err) || !c.alive()) return;
      submitMsg.replaceChildren(errorView(err, () => submit()));
    } finally {
      submitBtn.disabled = false;
      submitBtn.classList.remove('is-loading');
    }
  }

  root.replaceChildren(h('div', { class: 'report-screen' },
    pageHead({ title: t('report.title'), badge: t('report.badge'), badgeIcon: 'lock' }),
    h('p', { class: 'alert-brand' }, icon('check'), h('span', { text: t('report.anon') })),
    draft.check_id !== null || draft.ad_text ? h('p', { class: 'notice', text: t('report.prefilled') }) : null,
    h('form', { class: 'form form-grid', novalidate: true, onsubmit: submit },
      fScheme.node, fCountry.node, fChannel.node, fPhone.node, fCard.node, fLink.node, fAd.node,
      submitMsg,
      submitBtn)));
  fillCountries();
}

export function render(root, params, ctx) {
  if (state.reportPrefill) {
    draft = { ...EMPTY, ...state.reportPrefill };
    state.reportPrefill = null;
    thanks = null;
  }
  currentCtx = ctx;
  if (thanks) renderThanks(root);
  else renderForm(root, ctx);
  return () => {
    // Экран «Спасибо» сохраняется только при перерисовке (смена языка), а не при уходе со страницы.
    if (location.hash !== '#/report') thanks = null;
  };
}
