// #/result/{id} — карточка результата проверки.

import { t } from '../i18n.js';
import {
  h, icon, toast, copyText, shareWithFeedback, skeletonView, errorView, isAbort,
  RISK_ICONS, riskLevel, plural, schemeLabel, speak, stopSpeaking, voiceSupported, getVoiceEnabled
} from '../ui.js';
import { getCheck } from '../api.js';
import { state, recallInput } from '../store.js';
import { navigate } from '../router.js';

const REPORT_SCHEMES = ['prepayment', 'fake_visa', 'fake_agency', 'no_contract', 'other'];

// Номер карты, телефон, @username/ссылка из текста — для автозаполнения жалобы.
export function extractIdentifiers(text) {
  const s = String(text || '');
  const out = { phone: '', card: '', username_or_url: '' };
  // Без lookbehind — его нет в Safari до 16.4.
  const card = s.match(/(?:^|[^\d+])((?:\d[ -]?){15,18}\d)(?!\d)/);
  let rest = s;
  if (card) {
    out.card = card[1].replace(/\D/g, '');
    rest = s.replace(card[1], ' ');
  }
  const phone = rest.match(/\+?\d[\d\s\-()]{7,16}\d/);
  if (phone) {
    const d = phone[0].replace(/\D/g, '');
    if (d.length >= 9 && d.length <= 15) out.phone = (phone[0].trim().startsWith('+') ? '+' : '') + d;
  }
  const link = s.match(/https?:\/\/[^\s]+|(?:t\.me|wa\.me)\/[^\s]+/i);
  const user = s.match(/(?:^|\s)(@[A-Za-z0-9_]{3,32})/);
  if (link) out.username_or_url = link[0].replace(/[.,;!?)]+$/, '');
  else if (user) out.username_or_url = user[1];
  return out;
}

function prefillFromResult(result) {
  const source = result.extracted_text || recallInput(result.check_id) || '';
  const ids = extractIdentifiers(source);
  return {
    check_id: typeof result.check_id === 'number' ? result.check_id : null,
    scheme_type: REPORT_SCHEMES.includes(result.scheme_type) ? result.scheme_type : (result.scheme_type ? 'other' : ''),
    country: result.country || '',
    channel: '',
    phone: ids.phone,
    card: ids.card,
    username_or_url: ids.username_or_url,
    ad_text: source
  };
}

function resultUrl(id) {
  return `${location.origin}${location.pathname}#/result/${encodeURIComponent(id)}`;
}

function renderResult(root, result) {
  const level = riskLevel(result.risk_level);
  // Аренда, продажа и т. п.: не вакансия — не «мало данных», и жаловаться не на что.
  const notJob = result.topic === 'not_job' && level === 'unknown';
  const word = notJob ? t('risk.not_job') : t(`risk.${level}`);
  const bannerIcon = notJob ? 'ℹ️' : RISK_ICONS[level];
  const flags = Array.isArray(result.red_flags) ? result.red_flags : [];
  const matches = result.matches || {};
  const similar = Array.isArray(matches.similar_reports) ? matches.similar_reports : [];
  const identifiers = Array.isArray(matches.identifiers) ? matches.identifiers : [];
  const questions = Array.isArray(result.questions) ? result.questions : [];
  const reply = result.suggested_reply || '';

  const canSpeak = voiceSupported() && getVoiceEnabled();
  const speakText = () => [word, result.summary, ...flags.map((f) => f.title)].filter(Boolean).join('. ');

  const banner = h('section', { class: `risk-banner risk-${level}`, 'aria-label': t('result.risk_label') },
    h('div', { class: 'risk-main' },
      h('span', { class: 'risk-icon', 'aria-hidden': 'true', text: bannerIcon }),
      h('div', null,
        h('h1', { class: 'risk-word', text: word }),
        h('p', { class: 'risk-sub', text: notJob ? t('risk.not_job_hint') : t(`risk.${level}_hint`) }))),
    canSpeak ? h('button', {
      class: 'icon-btn speak-btn', type: 'button', 'aria-label': t('result.speak'), title: t('result.speak'),
      onclick: () => speak(speakText())
    }, icon('speaker')) : null);

  const sections = [banner];

  if (result.fallback) {
    sections.push(h('p', { class: 'notice', role: 'note' }, h('span', { 'aria-hidden': 'true' }, 'ℹ️ '), t('result.fallback')));
  }

  if (result.summary) sections.push(h('p', { class: 'summary', text: result.summary }));
  if (notJob) sections.push(h('p', { class: 'notice', role: 'note' }, h('span', { 'aria-hidden': 'true' }, '💡 '), t('result.not_job_tip')));

  if (flags.length) {
    sections.push(h('section', { class: 'block' },
      h('h2', { text: t('result.flags_title') }),
      h('ul', { class: 'flag-list' }, flags.map((f) => h('li', { class: `flag-card risk-border-${level}` },
        h('h3', { text: f.title || '' }),
        f.explanation ? h('p', { text: f.explanation }) : null,
        f.quote ? h('blockquote', { class: 'quote', text: `«${f.quote}»` }) : null,
        f.legal_ref ? h('p', { class: 'legal-ref' }, '⚖️ ', t('result.legal_prefix'), ' ', f.legal_ref) : null)))));
  }

  if (similar.length || identifiers.length) {
    sections.push(h('section', { class: 'block block-alert' },
      h('h2', null, h('span', { 'aria-hidden': 'true' }, '⚠️ '), t('result.matches_title')),
      h('ul', { class: 'match-list' },
        identifiers.map((m) => h('li', null,
          h('span', { class: 'match-id', text: m.display || '' }),
          h('span', { class: 'match-count', text: plural('result.reports_count', Number(m.reports_count) || 0) }))),
        similar.map((m) => h('li', null,
          h('span', { text: t('result.similar_ad', { percent: Math.round((Number(m.similarity) || 0) * 100) }) }),
          h('span', { class: 'match-count', text: [schemeLabel(m.scheme_type), m.country].filter(Boolean).join(' · ') }))))));
  }

  if (questions.length) {
    sections.push(h('section', { class: 'block' },
      h('h2', { text: t('result.questions_title') }),
      h('ol', { class: 'question-list' }, questions.map((q) => h('li', { text: q })))));
  }

  if (reply) {
    sections.push(h('section', { class: 'block reply-block' },
      h('h2', { text: t('result.reply_title') }),
      h('p', { class: 'reply-text', text: reply }),
      h('div', { class: 'btn-row' },
        h('button', {
          class: 'btn btn-secondary', type: 'button',
          onclick: async () => toast(t((await copyText(reply)) ? 'common.copied' : 'common.copy_failed'))
        }, icon('copy'), h('span', { text: t('result.copy') })),
        h('a', {
          class: 'btn btn-whatsapp', href: `https://wa.me/?text=${encodeURIComponent(reply)}`,
          target: '_blank', rel: 'noopener noreferrer'
        }, icon('whatsapp'), h('span', { text: t('result.whatsapp') })))));
  }

  sections.push(h('div', { class: 'action-stack' },
    notJob ? null : h('button', {
      class: 'btn btn-primary btn-block', type: 'button',
      onclick: () => { state.reportPrefill = prefillFromResult(result); navigate('/report'); }
    }, icon('report'), h('span', { text: t('result.report') })),
    h('button', {
      class: 'btn btn-secondary btn-block', type: 'button',
      onclick: () => shareWithFeedback({
        title: 'ONeSafe',
        text: `${bannerIcon} ${word}\n${result.summary || ''}\n\n${t('result.share_footer')}`,
        url: resultUrl(result.check_id)
      })
    }, icon('share'), h('span', { text: t('result.share') }))));

  if (result.extracted_text) {
    sections.push(h('details', { class: 'block details' },
      h('summary', { text: t('result.extracted_title') }),
      h('p', { class: 'extracted', text: result.extracted_text })));
  }

  sections.push(
    h('p', { class: 'fine-print', text: t('result.disclaimer') }),
    h('a', { class: 'btn btn-ghost btn-block', href: '#/check', text: t('result.check_another') }));

  root.replaceChildren(h('div', { class: 'result-screen' }, sections));
}

export function render(root, [id], ctx) {
  const cached = state.results.get(String(id));
  if (cached) {
    renderResult(root, cached);
    return stopSpeaking;
  }

  async function load() {
    root.replaceChildren(h('div', { class: 'result-screen' }, h('div', { class: 'skeleton skeleton-banner' }), skeletonView(4)));
    try {
      const result = await getCheck(id, { signal: ctx.signal });
      if (!ctx.alive()) return;
      state.results.set(String(id), result);
      renderResult(root, result);
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      root.replaceChildren(errorView(err, load),
        h('a', { class: 'btn btn-ghost btn-block', href: '#/check', text: t('result.check_another') }));
    }
  }
  load();
  return stopSpeaking;
}
