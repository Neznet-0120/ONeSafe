// #/settings — язык, тема, озвучка ответов, «Что мы храним».

import { t, getLang, setLang, LANGS } from '../i18n.js';
import { getThemePref, setThemePref, onThemeChange } from '../theme.js';
import { h, icon, pageHead, voiceSupported, getVoiceEnabled, setVoiceEnabled, speak } from '../ui.js';
import { writeLocal, ONBOARDED_KEY } from '../store.js';
import { navigate } from '../router.js';

const THEMES = ['system', 'light', 'dark'];

function segmented(name, options, value, onChange) {
  return h('div', { class: 'segmented', role: 'radiogroup' }, options.map((o) => {
    const id = `${name}-${o.value}`;
    const radio = h('input', { type: 'radio', name, id, value: o.value, checked: o.value === value });
    radio.addEventListener('change', () => { if (radio.checked) onChange(o.value); });
    return h('span', { class: 'segment' }, radio, h('label', { for: id, lang: o.lang || null, text: o.label }));
  }));
}

export function render(root) {
  const voiceOk = voiceSupported();
  const voiceToggle = h('input', { type: 'checkbox', id: 'voice-toggle', class: 'switch', checked: getVoiceEnabled(), disabled: !voiceOk });
  voiceToggle.addEventListener('change', () => setVoiceEnabled(voiceToggle.checked));

  root.append(h('div', { class: 'settings-screen' },
    pageHead({ title: t('settings.title'), backHref: '#/more' }),

    h('section', { class: 'block' },
      h('h2', { id: 'lang-title', text: t('settings.language') }),
      segmented('lang', LANGS.map((code) => ({ value: code, label: t(`lang.${code}`), lang: code })), getLang(), (v) => setLang(v))),

    h('section', { class: 'block' },
      h('h2', { text: t('settings.theme') }),
      segmented('theme', THEMES.map((v) => ({ value: v, label: t(`theme.${v}`) })), getThemePref(), (v) => setThemePref(v))),

    h('section', { class: 'block' },
      h('div', { class: 'switch-row' },
        h('label', { for: 'voice-toggle' },
          h('span', { class: 'switch-title', text: t('settings.voice') }),
          h('span', { class: 'switch-desc', text: voiceOk ? t('settings.voice_desc') : t('settings.voice_unsupported') })),
        voiceToggle),
      voiceOk ? h('button', {
        class: 'btn btn-ghost btn-sm voice-test', type: 'button', onclick: () => speak(t('settings.voice_sample'))
      }, icon('speaker'), h('span', { text: t('settings.voice_test') })) : null),

    h('a', { class: 'menu-item', href: '#/privacy' },
      h('span', { class: 'icon-tile' }, icon('lock')),
      h('span', { class: 'menu-text' }, h('span', { class: 'menu-title', text: t('more.privacy') })),
      icon('chevron', 'icon chevron')),

    h('button', {
      class: 'btn btn-ghost btn-block', type: 'button',
      onclick: () => { writeLocal(ONBOARDED_KEY, false); navigate('/onboarding'); }
    }, t('settings.show_onboarding'))));

  // Тему можно сменить и кнопкой в шапке — держим переключатель в соответствии.
  return onThemeChange((eff, pref) => {
    const radio = root.querySelector(`input[name="theme"][value="${pref}"]`);
    if (radio) radio.checked = true;
  });
}
