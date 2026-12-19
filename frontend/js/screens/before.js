// #/before — сетка стран; #/before/{code} — карточка страны (контракт 4.7).

import { t, getLang } from '../i18n.js';
import { h, icon, skeletonView, errorView, emptyView, isAbort, pageHead, plural } from '../ui.js';
import { loadCountries, loadCountry } from '../countries.js';
import { readLocal, writeLocal } from '../store.js';

const GENERIC_RIGHTS = ['before.right_1', 'before.right_2', 'before.right_3'];
const GENERIC_CHECKLIST = ['before.check_1', 'before.check_2', 'before.check_3', 'before.check_4'];
const checklistKey = (code) => `onesafe.checklist.${code}`;

function cachedNote(cached) {
  return cached ? h('p', { class: 'notice', role: 'note' }, h('span', { 'aria-hidden': 'true' }, '📡 '), t('before.cached')) : null;
}

function renderGrid(root, ctx) {
  const body = h('div');
  const badgeText = h('span');
  const badge = h('span', { class: 'page-badge', hidden: true }, icon('globe'), badgeText);
  root.append(h('div', { class: 'before-screen' },
    pageHead({ title: t('before.title'), badgeNode: badge, lead: t('before.lead'), backHref: '#/more' }),
    body,
    h('p', { class: 'fine-print', text: t('before.disclaimer') })));

  async function load() {
    body.replaceChildren(skeletonView(4));
    try {
      const { data, cached } = await loadCountries(getLang(), ctx.signal);
      if (!ctx.alive()) return;
      if (!Array.isArray(data) || !data.length) {
        body.replaceChildren(emptyView('before.empty'));
        return;
      }
      badgeText.textContent = plural('before.countries_count', data.length);
      badge.hidden = false;
      body.replaceChildren(
        cachedNote(cached) || '',
        h('ul', { class: 'country-grid' }, data.map((c) => h('li', null,
          h('a', { class: 'country-card', href: `#/before/${encodeURIComponent(c.code)}` },
            h('span', { class: 'country-flag', 'aria-hidden': 'true', text: c.flag || '🏳️' }),
            h('span', { class: 'country-name', text: c.name }),
            c.has_agreement ? h('span', { class: 'badge', text: t('before.has_agreement') }) : null)))));
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      body.replaceChildren(errorView(err, load));
    }
  }
  load();
}

function list(items, cls) {
  return h('ul', { class: cls }, items.map((x) => h('li', { text: x })));
}

function checklist(code, items) {
  const done = readLocal(checklistKey(code), {});
  return h('ul', { class: 'todo-list' }, items.map((text, i) => {
    const id = `todo-${code}-${i}`;
    const box = h('input', { type: 'checkbox', id, checked: !!done[i] });
    box.addEventListener('change', () => {
      const state = readLocal(checklistKey(code), {});
      state[i] = box.checked;
      writeLocal(checklistKey(code), state);
    });
    return h('li', null, box, h('label', { for: id, text }));
  }));
}

function renderCountry(root, code, ctx) {
  const upper = code.toUpperCase();
  const body = h('div');
  const title = h('h1', { text: t('before.title') });
  root.append(h('div', { class: 'country-screen' },
    h('div', { class: 'screen-title' },
      h('a', { class: 'back-link', href: '#/before', 'aria-label': t('common.back') }, icon('back')),
      title),
    body));

  async function load() {
    body.replaceChildren(skeletonView(5));
    try {
      const { data: c, cached } = await loadCountry(upper, getLang(), ctx.signal);
      if (!ctx.alive()) return;
      title.textContent = `${c.flag || ''} ${c.name || upper}`.trim();
      const agreements = Array.isArray(c.agreements) ? c.agreements : [];
      const rights = Array.isArray(c.rights) && c.rights.length ? c.rights : GENERIC_RIGHTS.map((k) => t(k));
      const todo = Array.isArray(c.checklist) && c.checklist.length ? c.checklist : GENERIC_CHECKLIST.map((k) => t(k));
      const detailed = agreements.length || c.summary;

      // Нативный replaceChildren превращает null в текст «null» — пустые блоки отфильтровываем.
      body.replaceChildren(...[
        cachedNote(cached) || '',
        h('div', { class: 'badge-row' },
          c.has_agreement ? h('span', { class: 'badge', text: t('before.has_agreement') }) : h('span', { class: 'badge badge-muted', text: t('before.no_agreement') }),
          c.official_recruitment ? h('span', { class: 'badge', text: t('before.official_recruitment') }) : null),
        detailed ? null : h('p', { class: 'notice', text: t('before.no_details') }),
        c.summary ? h('section', { class: 'block' }, h('h2', { text: t('before.summary') }), h('p', { text: c.summary })) : null,
        agreements.length ? h('section', { class: 'block' }, h('h2', { text: t('before.agreements') }), list(agreements, 'doc-list')) : null,
        h('section', { class: 'block' }, h('h2', { text: t('before.rights') }), list(rights, 'rights-list')),
        h('section', { class: 'block' }, h('h2', { text: t('before.checklist') }), checklist(upper, todo)),
        h('section', { class: 'block' },
          h('h2', { text: t('before.where_to_go') }),
          h('p', { text: c.where_to_go || t('before.where_default') })),
        h('p', { class: 'fine-print', text: t('before.disclaimer') }),
        h('a', { class: 'btn btn-secondary btn-block', href: '#/help', text: t('before.free_help') })
      ].filter(Boolean));
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      body.replaceChildren(errorView(err, load),
        h('a', { class: 'btn btn-ghost btn-block', href: '#/before', text: t('before.all_countries') }));
    }
  }
  load();
}

export function render(root, params, ctx) {
  if (params && params[0]) renderCountry(root, params[0], ctx);
  else renderGrid(root, ctx);
}
