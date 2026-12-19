// #/help — «Ваши права бесплатно» (ст. 17–18), контакты с кнопкой звонка, жалобы и рейтинг работодателей (ст. 22).

import { t } from '../i18n.js';
import { h, icon, pageHead } from '../ui.js';
import { CONTACTS } from '../contacts.js';

export function render(root) {
  const employerInfo = h('div', { class: 'block employer-info', hidden: true },
    h('p', { text: t('help.employer_text') }),
    h('a', { class: 'btn btn-primary btn-block', href: '#/report' }, icon('report'), h('span', { text: t('help.employer_go') })));

  const employerBtn = h('button', {
    class: 'btn btn-secondary btn-block employer-btn', type: 'button', 'aria-expanded': 'false',
    onclick: () => {
      employerInfo.hidden = !employerInfo.hidden;
      employerBtn.setAttribute('aria-expanded', String(!employerInfo.hidden));
    }
  }, icon('report'), h('span', { text: t('help.employer_button') }));

  root.append(h('div', { class: 'help-screen' },
    pageHead({ title: t('help.title'), backHref: '#/more' }),
    h('section', { class: 'block rights-card' },
      h('h2', null, h('span', { 'aria-hidden': 'true' }, '⚖️ '), t('help.rights_title')),
      h('ul', { class: 'rights-list' },
        h('li', { text: t('help.right_legal') }),
        h('li', { text: t('help.right_info') }),
        h('li', { text: t('help.right_agency') })),
      h('p', { class: 'legal-ref mono', text: t('help.rights_ref') })),
    h('section', { class: 'block' },
      h('h2', { text: t('help.contacts_title') }),
      h('ul', { class: 'contact-list' }, CONTACTS.map((c) => h('li', { class: 'contact' },
        h('div', { class: 'contact-text' },
          h('p', { class: 'contact-name', text: t(`help.contact.${c.id}.name`) }),
          h('p', { class: 'contact-desc', text: t(`help.contact.${c.id}.desc`) })),
        c.phone
          ? h('a', { class: 'btn btn-call', href: `tel:${c.phone.replace(/[^\d+]/g, '')}`, 'aria-label': `${t('help.call')}: ${t(`help.contact.${c.id}.name`)}` },
            icon('phone'), h('span', { text: c.phone }))
          : h('span', { class: 'btn btn-call is-disabled', 'aria-disabled': 'true', text: t('help.phone_pending') }))))),
    employerBtn,
    employerInfo,
    h('p', { class: 'fine-print', text: t('help.disclaimer') })));
}
