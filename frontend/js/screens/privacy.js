// #/privacy — «Что мы храним».

import { t } from '../i18n.js';
import { h, icon, pageHead } from '../ui.js';

const POINTS = [
  { icon: 'eyeoff', key: 'privacy.no_account' },
  { icon: 'check', key: 'privacy.anonymous' },
  { icon: 'lock', key: 'privacy.card_hash' },
  { icon: 'chat', key: 'privacy.text_use' },
  { icon: 'smartphone', key: 'privacy.local' },
  { icon: 'diamond', key: 'privacy.decision' }
];

export function render(root) {
  root.append(h('div', { class: 'privacy-screen' },
    pageHead({ title: t('privacy.title'), badge: t('privacy.badge'), badgeIcon: 'check', lead: t('privacy.lead'), backHref: '#/more' }),
    h('ul', { class: 'point-list' }, POINTS.map((p) => h('li', null,
      h('span', { class: 'icon-tile' }, icon(p.icon)),
      h('p', { text: t(p.key) }))))));
}
