// #/pay — проверка номера карты или телефона перед оплатой (контракт 4.5).

import { t } from '../i18n.js';
import { h, icon, loadingView, errorView, isAbort, pageHead, plural, formatDate, schemeLabel } from '../ui.js';
import { checkIdentifier } from '../api.js';

let lastValue = '';

export function render(root, params, ctx) {
  const resultBox = h('div', { class: 'pay-result', 'aria-live': 'polite' });
  const inputEl = h('input', {
    id: 'pay-input', class: 'input-lg mono', type: 'text', inputmode: 'tel', autocomplete: 'off',
    placeholder: t('pay.placeholder'), 'aria-describedby': 'pay-hint'
  });
  inputEl.value = lastValue;
  inputEl.addEventListener('input', () => { lastValue = inputEl.value; });

  let controller = null;

  async function run(e) {
    if (e) e.preventDefault();
    const value = inputEl.value.trim();
    if (!value) {
      resultBox.replaceChildren(h('p', { class: 'inline-hint', role: 'alert', text: t('pay.empty') }));
      inputEl.focus();
      return;
    }
    if (controller) controller.abort();
    controller = new AbortController();
    const own = controller;
    ctx.signal.addEventListener('abort', () => own.abort(), { once: true });
    resultBox.replaceChildren(loadingView('pay.loading'));
    try {
      const res = await checkIdentifier(value, { signal: own.signal });
      if (!ctx.alive() || own !== controller) return;
      const count = Number(res.reports_count) || 0;
      if (count > 0) {
        resultBox.replaceChildren(h('div', { class: 'id-card id-card-danger', role: 'alert' },
          h('p', { class: 'id-card-title' }, h('span', { 'aria-hidden': 'true' }, '🔴 '), plural('pay.found', count)),
          h('p', { class: 'id-display', text: res.display || value }),
          res.last_report_at ? h('p', { text: t('pay.last_report', { date: formatDate(res.last_report_at) }) }) : null,
          Array.isArray(res.schemes) && res.schemes.length
            ? h('p', { text: t('pay.schemes', { list: res.schemes.map(schemeLabel).join(', ') }) }) : null,
          h('p', { class: 'id-advice', text: t('pay.found_advice') }),
          h('a', { class: 'btn btn-secondary btn-block', href: '#/report' }, icon('report'), h('span', { text: t('pay.report') }))));
      } else {
        resultBox.replaceChildren(h('div', { class: 'id-card id-card-ok' },
          h('p', { class: 'id-card-title' }, h('span', { 'aria-hidden': 'true' }, '🟢 '), t('pay.none')),
          h('p', { class: 'id-display', text: res.display || value })));
      }
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      resultBox.replaceChildren(errorView(err, () => run()));
    }
  }

  root.append(h('div', { class: 'pay-screen' },
    pageHead({ title: t('pay.title'), lead: t('pay.lead'), backHref: '#/more' }),
    h('form', { class: 'form block pay-form', novalidate: true, onsubmit: run },
      h('div', { class: 'field' },
        h('label', { for: 'pay-input', text: t('pay.label') }),
        h('p', { class: 'field-hint', id: 'pay-hint', text: t('pay.hint') }),
        inputEl),
      h('button', { class: 'btn btn-primary btn-block btn-lg', type: 'submit' }, icon('check'), h('span', { text: t('pay.button') }))),
    resultBox,
    h('div', { class: 'reminder' },
      h('span', { class: 'icon-tile' }, icon('card')),
      h('p', { text: t('pay.reminder') }))));
}
