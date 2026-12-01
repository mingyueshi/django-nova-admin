'use strict';
(() => {
    const {scope, model, sections, layout, unnamedSection} = document.currentScript.dataset;
    const form = document.querySelector('body.change-form #content-main > form');
    if (!form) return;
    const sideTabs = layout === 'side-tabs';

    const storagePrefix = scope && model ? 'nova.form.sections.v1.' + scope + '.' + model + '.' : '';
    const errors = Array.from(form.querySelectorAll('.errorlist')).filter(list => list.textContent.trim());
    function reveal(element) {
        for (let parent = element.parentElement; parent && parent !== form; parent = parent.parentElement) {
            if (parent.matches('details')) parent.open = true;
        }
    }
    errors.forEach(reveal);

    const groups = [];
    for (const heading of form.querySelectorAll('fieldset.module :is(.fieldset-heading, .inline-heading)[id]')) {
        const group = heading.closest('fieldset.module');
        const inline = group.closest('.inline-group');
        if ((inline && !heading.matches('.inline-heading')) || group.parentElement.closest('fieldset.module') ||
            group.closest('.empty-form, [hidden], .hidden') || !heading.getClientRects().length) continue;
        groups.push({heading, group, inline, details: group.querySelector(':scope > details')});
    }

    if (sideTabs && unnamedSection && groups.length) {
        const first = form.querySelector(':scope > div > fieldset.module');
        if (first && first !== groups[0].group && !first.hasAttribute('aria-labelledby') &&
            !first.matches('[hidden], .hidden') && first.getClientRects().length) {
            const heading = document.createElement('h2');
            heading.className = 'fieldset-heading';
            heading.id = form.id + '-first-section-heading';
            heading.textContent = unnamedSection;
            first.setAttribute('aria-labelledby', heading.id);
            first.prepend(heading);
            groups.unshift({heading, group: first});
        }
    }

    const useTabs = (layout === 'tabs' || sideTabs) && groups.length > 1;
    const links = document.createElement(useTabs ? 'div' : 'nav');
    links.className = 'nova-form-sections';
    links.setAttribute('aria-label', sections);

    function buildTabs() {
        links.setAttribute('role', 'tablist');
        const first = groups[0].inline || groups[0].group;
        let tabLayout;
        const vertical = sideTabs ? window.matchMedia('screen and (min-width: 1025px)') : null;
        if (vertical) {
            tabLayout = document.createElement('div');
            tabLayout.className = 'nova-form-tabs-side';
            first.before(tabLayout);
            tabLayout.append(links);
            const setOrientation = () => links.setAttribute('aria-orientation', vertical.matches ? 'vertical' : 'horizontal');
            setOrientation();
            vertical.addEventListener('change', setOrientation);
        } else {
            first.before(links);
        }
        const previews = Array.from(form.querySelectorAll('template[data-nova-form-tab-field]'));
        const items = groups.map(({heading, group, inline, details}) => {
            const section = inline || group;
            const panel = document.createElement('div');
            panel.className = 'nova-form-tabpanel';
            panel.id = heading.id + '-panel';
            panel.tabIndex = 0;
            panel.setAttribute('role', 'tabpanel');
            if (tabLayout) tabLayout.append(panel);
            else section.before(panel);
            panel.append(section);

            // The tab now controls the group's visibility. Retain the native heading and fields.
            if (details && heading.parentElement.matches('summary')) {
                heading.parentElement.replaceWith(heading);
                details.replaceWith(...details.childNodes);
                group.classList.remove('collapse');
            }

            const link = document.createElement('a');
            link.id = heading.id + '-tab';
            link.href = '#' + encodeURIComponent(heading.id);
            link.textContent = heading.textContent.trim();
            link.setAttribute('role', 'tab');
            link.setAttribute('aria-controls', panel.id);
            panel.setAttribute('aria-labelledby', link.id);

            const descriptions = [];
            // Match by field name so a reordered section keeps its own copy and icon.
            const preview = previews.find(template => group.getElementsByClassName('field-' + template.dataset.novaFormTabField).length);
            if (preview) {
                const content = preview.content.cloneNode(true);
                const title = content.querySelector('.nova-form-tab-title');
                const description = content.querySelector('.nova-form-tab-description');
                title.id = link.id + '-title';
                title.textContent = link.textContent;
                description.id = link.id + '-description';
                descriptions.push(description.id);
                link.setAttribute('aria-labelledby', title.id);
                panel.setAttribute('aria-labelledby', title.id);
                link.replaceChildren(content);
            }

            const error = errors.find(list => panel.contains(list));
            if (error) {
                if (!error.id) error.id = heading.id + '-tab-error';
                descriptions.push(error.id);
                link.setAttribute('data-nova-tab-error', '');
            }
            if (descriptions.length) link.setAttribute('aria-describedby', descriptions.join(' '));
            links.append(link);
            return {link, panel, error};
        });

        const activate = active => {
            for (const {link, panel} of items) {
                const selected = link === active.link;
                link.tabIndex = selected ? 0 : -1;
                link.setAttribute('aria-selected', String(selected));
                panel.hidden = !selected;
            }
        };
        const fromHash = () => {
            let target;
            try {
                target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
            } catch (_) {
                return;
            }
            return items.find(({panel}) => panel.contains(target));
        };
        items.forEach(({link}, index) => {
            link.addEventListener('click', event => {
                if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                activate(items[index]);
                if (location.hash !== link.hash) history.pushState(history.state, '', link.hash);
                link.focus({preventScroll: true});
            });
            link.addEventListener('keydown', event => {
                let next;
                const rtl = getComputedStyle(links).direction === 'rtl';
                switch (event.key) {
                case 'ArrowLeft':
                    if (vertical?.matches) return;
                    next = index + (rtl ? 1 : -1);
                    break;
                case 'ArrowRight':
                    if (vertical?.matches) return;
                    next = index + (rtl ? -1 : 1);
                    break;
                case 'ArrowUp':
                    if (!vertical?.matches) return;
                    next = index - 1;
                    break;
                case 'ArrowDown':
                    if (!vertical?.matches) return;
                    next = index + 1;
                    break;
                case 'Home': next = 0; break;
                case 'End': next = items.length - 1; break;
                case ' ': event.preventDefault(); link.click(); return;
                default: return;
                }
                event.preventDefault();
                const item = items[(next + items.length) % items.length];
                activate(item);
                history.replaceState(history.state, '', item.link.hash);
                item.link.focus();
            });
        });

        activate(items.find(item => item.error) || fromHash() || items[0]);
        window.addEventListener('hashchange', () => activate(fromHash() || items[0]));
    }

    function buildAnchorLinks() {
        for (const {heading, group, inline, details} of groups) {
            if (details && storagePrefix && !errors.some(error => group.contains(error))) {
                // Native heading IDs for main fieldsets are positional. Use their declared field names
                // so a permission-dependent insertion or reordering cannot inherit another group's state.
                const fields = Array.from(group.querySelectorAll('.form-row'))
                    .flatMap(row => Array.from(row.classList).filter(name => name.startsWith('field-'))).sort();
                const identity = inline?.id || (fields.length && JSON.stringify(fields));
                if (identity) {
                    const key = storagePrefix + identity;
                    try {
                        const saved = sessionStorage.getItem(key);
                        if (saved === '1' || saved === '0') details.open = saved === '1';
                    } catch (_) { /* Native disclosure still works without storage. */ }
                    let previous = details.open;
                    const remember = () => {
                        if (previous === details.open) return;
                        try {
                            sessionStorage.setItem(key, details.open ? '1' : '0');
                            previous = details.open;
                        } catch (_) { /* Tab-local preference only. */ }
                    };
                    details.addEventListener('toggle', remember);
                    // A link or refresh can navigate before the native toggle event is dispatched.
                    window.addEventListener('pagehide', remember);
                }
            }
            const link = document.createElement('a');
            link.href = '#' + encodeURIComponent(heading.id);
            link.textContent = heading.textContent.trim();
            heading.tabIndex = -1;
            link.addEventListener('click', event => {
                if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                reveal(heading);
                heading.focus({preventScroll: true});
            });
            links.append(link);
        }
        if (links.childElementCount > 1) {
            const first = form.querySelector('fieldset.module, .inline-group');
            if (first) first.before(links);
        }
    }
    if (useTabs) buildTabs();
    else buildAnchorLinks();

    // Wait for Django's add-form autofocus and enhanced widgets before selecting the error target.
    if (errors.length) {
        const focusError = () => {
            const error = errors[0];
            const container = error.closest('.fieldBox, .errors, td, .form-row');
            const field = container?.querySelector('[aria-invalid="true"]');
            if (field && !field.disabled && field.getClientRects().length) field.focus();
            if (field && document.activeElement === field) return;
            error.tabIndex = -1;
            error.focus();
        };
        if (document.readyState === 'complete') focusError();
        else window.addEventListener('load', focusError, {once: true});
    }
})();
