// #/onboarding — первый запуск: логотип, одна фраза о приложении, установка, «Начать».
// Язык выбирается переключателем TJ / RU / EN в шапке.

import { t } from '../i18n.js';
import { h, icon, isStandalone, isIOS } from '../ui.js';
import { state, writeLocal, ONBOARDED_KEY } from '../store.js';
import { navigate } from '../router.js';

export function render(root) {
  const installHint = h('p', { class: 'onboarding-install-hint hint-card', role: 'status', hidden: true });

  async function onInstall() {
    const ev = state.deferredInstall;
    if (ev) {
      try {
        await ev.prompt();
        state.deferredInstall = null;
        try { await ev.userChoice; } catch (e) { /* пользователь закрыл окно */ }
        renderInstall();
        return;
      } catch (e) {
        /* браузер не показал окно — ниже покажем инструкцию */
      }
    }
    // Браузер не дал системного окна установки — показываем, как установить вручную.
    installHint.textContent = t(isIOS() ? 'onboarding.install_ios' : 'onboarding.install_other');
    installHint.hidden = false;
  }

  const installBtn = h('button', { class: 'btn btn-secondary btn-block onboarding-install', type: 'button', onclick: onInstall },
    icon('smartphone'), h('span', { text: t('onboarding.install') }));

  function renderInstall() {
    const show = !isStandalone();
    installBtn.hidden = !show;
    if (!show) installHint.hidden = true;
  }

  root.append(
    h('div', { class: 'onboarding' },
      h('div', { class: 'onboarding-hero' },
        h('img', { class: 'onboarding-logo', src: 'icons/icon.svg', alt: '', width: 72, height: 72 }),
        h('h1', { class: 'onboarding-title', text: 'ONeSafe' }),
        h('p', { class: 'onboarding-lead', text: t('onboarding.lead') })),
      h('div', { class: 'onboarding-actions' },
        installBtn,
        installHint,
        h('button', {
          class: 'btn btn-primary btn-block btn-lg', type: 'button',
          onclick: () => { writeLocal(ONBOARDED_KEY, true); navigate('/check'); }
        }, t('onboarding.start')))
    )
  );
  renderInstall();

  const onInstallable = () => renderInstall();
  document.addEventListener('onesafe:installable', onInstallable);
  return () => document.removeEventListener('onesafe:installable', onInstallable);
}
