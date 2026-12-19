// #/pay — проверка перед оплатой: 4 вопроса по одному на экран + номер карты/телефона → вердикт (POST /api/pay-check).
// Номер — только один из сигналов: мошенники меняют карты за минуту, поэтому «жалоб нет» ≠ «безопасно».

import { t, getLang, has } from '../i18n.js';
import { h, icon, loadingView, errorView, isAbort, pageHead, plural, formatDate, schemeLabel, RISK_ICONS, riskLevel } from '../ui.js';
import { payCheck } from '../api.js';
import { loadCountries } from '../countries.js';

// Один вопрос на экран: крупные варианты с иконкой, нажал — следующий шаг (низкая цифровая грамотность).
const QUESTIONS = [
  { name: 'pay_to', options: [['personal_card', '💳'], ['company_account', '🏢'], ['cash', '💵'], ['unknown', '❓']] },
  { name: 'purpose', options: [['job_place', '🧰'], ['visa', '🛂'], ['ticket', '✈️'], ['medical', '🩺'], ['documents', '📄'], ['other', '➕']] },
  { name: 'contract', options: [['yes', '✅'], ['no', '❌']] },
  { name: 'license', options: [['yes', '✅'], ['no', '❌'], ['unknown', '❓']] }
];
const LAST_STEP = QUESTIONS.length; // номер карты + необязательные детали
const SIGNAL_BORDER = { high: 'high', medium: 'medium', info: 'unknown' };

// Ответы живут, пока открыто приложение: можно сходить на «Проверить» и вернуться.
const draft = { step: 0, value: '', country: '', agency: '', pay_to: '', purpose: '', contract: '', license: '' };

function resetDraft() {
  Object.assign(draft, { step: 0, value: '', country: '', agency: '', pay_to: '', purpose: '', contract: '', license: '' });
}

function progress(step) {
  const total = QUESTIONS.length + 1;
  return h('div', { class: 'wizard-progress' },
    h('p', { class: 'wizard-count', text: t('pay.step', { n: step + 1, total }) }),
    h('div', { class: 'wizard-bar', role: 'progressbar', 'aria-valuemin': 1, 'aria-valuemax': total, 'aria-valuenow': step + 1 },
      h('span', { style: `width:${Math.round(((step + 1) / total) * 100)}%` })));
}

function optionButton(q, value, emoji, onPick) {
  const hintKey = `pay.h.${q.name}.${value}`;
  const selected = draft[q.name] === value;
  return h('button', {
    class: `option-btn${selected ? ' is-selected' : ''}`, type: 'button', role: 'radio',
    'aria-checked': selected ? 'true' : 'false', onclick: () => onPick(value)
  },
    h('span', { class: 'option-emoji', 'aria-hidden': 'true', text: emoji }),
    h('span', { class: 'option-text' },
      h('span', { class: 'option-label', text: t(`pay.a.${q.name}.${value}`) }),
      has(hintKey) ? h('span', { class: 'option-hint', text: t(hintKey) }) : null),
    icon('chevron', 'icon option-chevron'));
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
  const stage = h('div', { class: 'pay-stage', 'aria-live': 'polite' });
  let controller = null;

  function go(step) {
    draft.step = Math.max(0, Math.min(LAST_STEP, step));
    draw();
    const head = stage.querySelector('.wizard-question');
    if (head) head.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function nav(step, { skip = true } = {}) {
    return h('div', { class: 'wizard-nav' },
      step > 0
        ? h('button', { class: 'btn btn-ghost', type: 'button', onclick: () => go(step - 1) }, icon('back'), h('span', { text: t('common.back') }))
        : h('span'),
      skip ? h('button', {
        class: 'link-btn', type: 'button', text: t('pay.skip'),
        onclick: () => { draft[QUESTIONS[step].name] = ''; go(step + 1); }
      }) : null);
  }

  function questionStep(step) {
    const q = QUESTIONS[step];
    return h('section', { class: 'wizard-step block fade-in' },
      progress(step),
      h('h2', { class: 'wizard-question', tabindex: '-1', text: t(`pay.q.${q.name}`) }),
      h('div', { class: `option-list${q.options.length > 3 ? ' wide' : ''}`, role: 'radiogroup', 'aria-label': t(`pay.q.${q.name}`) },
        q.options.map(([value, emoji]) => optionButton(q, value, emoji, (v) => { draft[q.name] = v; go(step + 1); }))),
      nav(step));
  }

  function answersSummary() {
    const rows = QUESTIONS.filter((q) => draft[q.name]).map((q) => {
      const i = QUESTIONS.indexOf(q);
      return h('li', null,
        h('span', { class: 'answer-q', text: t(`pay.short.${q.name}`) }),
        h('span', { class: 'answer-a', text: t(`pay.a.${q.name}.${draft[q.name]}`) }),
        h('button', { class: 'link-btn', type: 'button', text: t('pay.change'), onclick: () => go(i) }));
    });
    return rows.length ? h('ul', { class: 'answer-list' }, rows) : null;
  }

  function lastStep() {
    const inputEl = h('input', {
      id: 'pay-input', class: 'input-lg mono', type: 'text', inputmode: 'tel', autocomplete: 'off',
      placeholder: t('pay.placeholder'), 'aria-describedby': 'pay-hint'
    });
    inputEl.value = draft.value;
    inputEl.addEventListener('input', () => { draft.value = inputEl.value; });

    const countryEl = h('select', { id: 'pay-country' }, h('option', { value: '', text: t('pay.country_none') }));
    countryEl.addEventListener('change', () => { draft.country = countryEl.value; });
    loadCountries(getLang(), ctx.signal).then(({ data }) => {
      if (!ctx.alive()) return;
      countryEl.append(...data.map((c) => h('option', { value: c.code, text: `${c.flag || ''} ${c.name}`.trim() })));
      countryEl.value = draft.country;
    }).catch(() => { /* без списка стран поле просто пустое */ });

    const agencyEl = h('input', {
      id: 'pay-agency', type: 'text', autocomplete: 'off', maxlength: 200, placeholder: t('pay.agency_placeholder')
    });
    agencyEl.value = draft.agency;
    agencyEl.addEventListener('input', () => { draft.agency = agencyEl.value; });

    const message = h('div', { class: 'pay-message', 'aria-live': 'polite' });
    const more = h('details', { class: 'more-details', open: !!(draft.country || draft.agency) },
      h('summary', { text: t('pay.more_details') }),
      h('div', { class: 'field' }, h('label', { for: 'pay-country', text: t('pay.country_label') }), countryEl),
      h('div', { class: 'field' }, h('label', { for: 'pay-agency', text: t('pay.agency_label') }), agencyEl));

    return h('form', { class: 'wizard-step block form fade-in', novalidate: true, onsubmit: (e) => run(e, message) },
      progress(LAST_STEP),
      h('h2', { class: 'wizard-question', tabindex: '-1', text: t('pay.q.value') }),
      h('div', { class: 'field' },
        h('label', { class: 'visually-hidden', for: 'pay-input', text: t('pay.label') }),
        h('p', { class: 'field-hint', id: 'pay-hint', text: t('pay.hint') }),
        inputEl),
      more,
      answersSummary(),
      message,
      h('button', { class: 'btn btn-primary btn-block btn-lg', type: 'submit' }, icon('check'), h('span', { text: t('pay.button') })),
      nav(LAST_STEP, { skip: false }));
  }

  async function run(e, message) {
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
    if (!(body.value || body.agency || QUESTIONS.some((q) => draft[q.name]))) {
      message.replaceChildren(h('p', { class: 'inline-hint', role: 'alert', text: t('pay.empty') }));
      return;
    }
    if (controller) controller.abort();
    controller = new AbortController();
    const own = controller;
    ctx.signal.addEventListener('abort', () => own.abort(), { once: true });
    stage.replaceChildren(loadingView('pay.loading'));
    try {
      const res = await payCheck(body, { signal: own.signal });
      if (!ctx.alive() || own !== controller) return;
      stage.replaceChildren(resultView(res),
        h('div', { class: 'wizard-nav' },
          h('button', { class: 'btn btn-ghost', type: 'button', onclick: () => go(LAST_STEP) }, icon('back'), h('span', { text: t('pay.edit_answers') })),
          h('button', { class: 'link-btn', type: 'button', text: t('pay.start_over'), onclick: () => { resetDraft(); go(0); } })));
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      stage.replaceChildren(errorView(err, () => go(LAST_STEP)));
    }
  }

  function draw() {
    stage.replaceChildren(draft.step < LAST_STEP ? questionStep(draft.step) : lastStep());
  }

  root.append(h('div', { class: 'pay-screen' },
    pageHead({ title: t('pay.title'), lead: t('pay.lead'), backHref: '#/more' }),
    stage,
    h('div', { class: 'reminder' },
      h('span', { class: 'icon-tile' }, icon('card')),
      h('p', { text: t('pay.reminder') }))));
  draw();
}
