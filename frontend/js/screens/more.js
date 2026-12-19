// #/more — меню «Ещё».

import { t } from '../i18n.js';
import { h, icon, screenTitle } from '../ui.js';

const ITEMS = [
  { href: '#/before', icon: 'globe', key: 'more.before', desc: 'more.before_desc' },
  { href: '#/pay', icon: 'card', key: 'more.pay', desc: 'more.pay_desc' },
  { href: '#/help', icon: 'help', key: 'more.help', desc: 'more.help_desc' },
  { href: '#/settings', icon: 'settings', key: 'more.settings', desc: 'more.settings_desc' },
  { href: '#/privacy', icon: 'lock', key: 'more.privacy', desc: 'more.privacy_desc' }
];

export function render(root) {
  root.append(h('div', { class: 'more-screen' },
    screenTitle('more.title'),
    h('ul', { class: 'menu-list' }, ITEMS.map((it) => h('li', null,
      h('a', { class: 'menu-item', href: it.href },
        h('span', { class: 'menu-icon' }, icon(it.icon)),
        h('span', { class: 'menu-text' },
          h('span', { class: 'menu-title', text: t(it.key) }),
          h('span', { class: 'menu-desc', text: t(it.desc) })),
        icon('chevron', 'icon chevron')))))));
}
