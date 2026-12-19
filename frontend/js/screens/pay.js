// #/pay — проверка перед оплатой: ситуация (4 вопроса) + номер карты/телефона → вердикт (POST /api/pay-check).
// Номер — только один из сигналов: мошенники меняют карты за минуту, поэтому «жалоб нет» ≠ «безопасно».

import { t, getLang } from '../i18n.js';
import { h, icon, loadingView, errorView, isAbort, pageHead, plural, formatDate, schemeLabel, RISK_ICONS, riskLevel } from '../ui.js';
import { payCheck } from '../api.js';
import { loadCountries } from '../countries.js';

const QUESTIONS = [
  { name: 'pay_to', options: ['personal_card', 'company_account', 'cash', 'unknown'] },
  { name: 'purpose', options: ['job_place', 'visa', 'ticket', 'medical', 'documents', 'other'] },
  { name: 'contract', options: ['yes', 'no'] },
  { name: 'license', options: ['yes', 'no', 'unknown'] }
];
const SIGNAL_BORDER = { high: 'high', medium: 'medium', info: 'unknown' };

// Ответы живут, пока открыто приложение: можно вернуться с экрана «Проверить» и не отвечать заново.
const draft = { value: '', country: '', agency: '', pay_to: '', purpose: '', contract: '', license: '' };

function choiceGroup(q) {
  const legendId = `pay-q-${q.name}`;
  return h('fieldset', { class: 'field choice-field' },
    h('legend', { id: legendId, class: 'field-label', text: t(`pay.q.${q.name}`) }),
    h('div', { class: 'choice-group', role: 'radiogroup', 'aria-labelledby': legendId }, q.options.map((value) => {
      const id = `pay-${q.name}-${value}`;
      const radio = h('input', { type: 'radio', name: `pay-${q.name}`, id, value, checked: draft[q.name] === value });
      radio.addEventListener('change', () => { if (radio.checked) draft[q.name] = value; });
      return h('span', { class: 'choice' }, radio, h('label', { for: id, text: t(`pay.a.${q.name}.${value}`) }));
    })));
}

function signalCard(s) {
  return h('li', { class: `flag-card risk-border-${SIGNAL_BORDER[s.level] || 'unknown'}` },
    h('h3', null, s.level === 'info' ? h('span', { 'aria-hidden': 'true' }, 'ℹ️ ') : null, s.title || ''),
    s.explanation ? h('p', { text: s.explanation }) : null,
    s.legal_ref ? h('p', { class: 'legal-ref' }, '⚖️ ', t('result.legal_prefix'), ' ', s.legal_ref) : null);
}

function numberBlock(info) {
  const count = Number(info.reports_count) || 0;
  const rows = [
    h('p', { class: 'id-display', text: info.display || '' }),
    h('p', { text: count ? plural('pay.found', count) : t('pay.zero') })
  ];
  if (count && info.last_report_at) rows.push(h('p', { text: t('pay.last_report', { date: formatDate(info.last_report_at) }) }));
  if (count && Array.isArray(info.schemes) && info.schemes.length) {
    rows.push(h('p', { text: t('pay.schemes', { list: info.schemes.map(schemeLabel).join(', ') }) }));
  }
  if (Array.isArray(info.linked) && info.linked.length) {
    rows.push(h('p', { text: t('pay.linked', { list: info.linked.map((x) => `${x.display} (${x.reports_count})`).join(', ') }) }));
  }
  if (info.lookups_recent) rows.push(h('p', { text: t('pay.lookups', { n: info.lookups_recent }) }));
  if (info.card && info.card.system_name) rows.push(h('p', { text: t('pay.card_system', { system: info.card.system_name }) }));
  return h('section', { class: 'block' }, h('h2', { text: t('pay.number_title') }), ...rows);
}

function resultView(res) {
  const level = riskLevel(res.risk_level);
  const signals = Array.isArray(res.signals) ? res.signals : [];
  const steps = Array.isArray(res.steps) ? res.steps : [];
  return h('div', { class: 'pay-verdict fade-in' },
    h('section', { class: `risk-banner risk-${level}`, role: 'alert' },
      h('div', { class: 'risk-main' },
        h('span', { class: 'risk-icon', 'aria-hidden': 'true', text: RISK_ICONS[level] }),
        h('div', null,
          h('h2', { class: 'risk-word', text: t(`risk.${level}`) }),
          h('p', { class: 'risk-sub', text: res.summary || '' })))),
    signals.length ? h('section', { class: 'block' },
      h('h2', { text: t('pay.signals_title') }),
      h('ul', { class: 'flag-list' }, signals.map(signalCard))) : null,
    res.identifier ? numberBlock(res.identifier) : null,
    steps.length ? h('section', { class: 'block' },
      h('h2', { text: t('pay.steps_title') }),
      h('ol', { class: 'step-list' }, steps.map((s) => h('li', { text: s })))) : null,
    h('div', { class: 'action-stack' },
      h('a', { class: 'btn btn-primary btn-block', href: '#/check' }, icon('check'), h('span', { text: t('pay.check_ad') })),
      h('a', { class: 'btn btn-secondary btn-block', href: '#/report' }, icon('report'), h('span', { text: t('pay.report') }))));
}

export function render(root, params, ctx) {
  const resultBox = h('div', { class: 'pay-result', 'aria-live': 'polite' });
  const inputEl = h('input', {
    id: 'pay-input', class: 'input-lg mono', type: 'text', inputmode: 'tel', autocomplete: 'off',
    placeholder: t('pay.placeholder'), 'aria-describedby': 'pay-hint'
  });
  inputEl.value = draft.value;
  inputEl.addEventListener('input', () => { draft.value = inputEl.value; });

  const countryEl = h('select', { id: 'pay-country', class: 'input' },
    h('option', { value: '', text: t('pay.country_none') }));
  countryEl.addEventListener('change', () => { draft.country = countryEl.value; });
  const agencyEl = h('input', {
    id: 'pay-agency', class: 'input', type: 'text', autocomplete: 'off', maxlength: 200,
    placeholder: t('pay.agency_placeholder')
  });
  agencyEl.value = draft.agency;
  agencyEl.addEventListener('input', () => { draft.agency = agencyEl.value; });

  loadCountries(getLang(), ctx.signal).then(({ data }) => {
    if (!ctx.alive()) return;
    countryEl.append(...data.map((c) => h('option', { value: c.code, text: `${c.flag || ''} ${c.name}`.trim() })));
    countryEl.value = draft.country;
  }).catch(() => { /* без списка стран — вопрос просто необязательный */ });

  let controller = null;

  async function run(e) {
    if (e) e.preventDefault();
    const body = {
      value: draft.value.trim() || null,
      pay_to: draft.pay_to || 'unknown',
      purpose: draft.purpose || 'unknown',
      contract: draft.contract || 'unknown',
      license: draft.license || 'unknown',
      country: draft.country || null,
      agency: draft.agency.trim() || null,
      lang: getLang()
    };
    const answered = body.value || body.agency || QUESTIONS.some((q) => draft[q.name]);
    if (!answered) {
      resultBox.replaceChildren(h('p', { class: 'inline-hint', role: 'alert', text: t('pay.empty') }));
      inputEl.focus();
      return;
    }
    if (controller) controller.abort();
    controller = new AbortController();
    const own = controller;
    ctx.signal.addEventListener('abort', () => own.abort(), { once: true });
    resultBox.replaceChildren(loadingView('pay.loading'));
    resultBox.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    try {
      const res = await payCheck(body, { signal: own.signal });
      if (!ctx.alive() || own !== controller) return;
      resultBox.replaceChildren(resultView(res));
      resultBox.scrollIntoView({ block: 'start', behavior: 'smooth' });
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      resultBox.replaceChildren(errorView(err, () => run()));
    }
  }

  root.append(h('div', { class: 'pay-screen' },
    pageHead({ title: t('pay.title'), lead: t('pay.lead'), backHref: '#/more' }),
    h('div', { class: 'reminder' },
      h('span', { class: 'icon-tile' }, icon('card')),
      h('p', { text: t('pay.reminder') })),
    h('form', { class: 'form block pay-form', novalidate: true, onsubmit: run },
      ...QUESTIONS.map(choiceGroup),
      h('div', { class: 'field' },
        h('label', { for: 'pay-input', text: t('pay.label') }),
        h('p', { class: 'field-hint', id: 'pay-hint', text: t('pay.hint') }),
        inputEl),
      h('div', { class: 'field' },
        h('label', { for: 'pay-country', text: t('pay.country_label') }),
        countryEl),
      h('div', { class: 'field' },
        h('label', { for: 'pay-agency', text: t('pay.agency_label') }),
        agencyEl),
      h('button', { class: 'btn btn-primary btn-block btn-lg', type: 'submit' }, icon('check'), h('span', { text: t('pay.button') }))),
    resultBox));
}
