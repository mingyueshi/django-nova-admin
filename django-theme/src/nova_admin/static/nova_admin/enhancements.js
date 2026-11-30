/* Presentation only: preserve Django's forms, controls, GET data and help. */
'use strict';
(() => {
    if (!document.body.classList.contains('nova-admin')) return;
    const script = document.currentScript || document.querySelector('script[data-nova-search-placeholder]');
    const label = (name, fallback) => script?.dataset[name] || fallback;
    const input = document.querySelector('#changelist-search #searchbar');
    if (input && !input.hasAttribute('placeholder') && !input.disabled && !input.readOnly) {
        const help = document.getElementById('searchbar_helptext');
        const text = (help?.textContent || script?.dataset.novaSearchPlaceholder || '').trim().replace(/\s+/g, ' ');
        if (text) input.placeholder = text.length > 120 ? `${text.slice(0, 119)}…` : text;
        if (help && !help.children.length && input.placeholder === text
            && document.querySelector('label[for="searchbar"]')) help.classList.add('visually-hidden');
    }

    const changelist = document.getElementById('changelist');
    if (!changelist || changelist.dataset.novaEnhanced) return;
    changelist.dataset.novaEnhanced = 'true';

    // Use Django's own links and state. In particular, primary and toggle have
    // different meanings for a secondary sort; never synthesize an `o` value.
    const sortedHeaders = changelist.querySelectorAll('#result_list thead th.sortable.sorted');
    changelist.querySelectorAll('#result_list thead th.sortable').forEach(header => {
        const text = header.querySelector('.text');
        const primary = text?.querySelector('a[href]');
        if (!primary) return;
        const options = header.querySelector('.sortoptions');
        const toggle = options?.querySelector('a.toggle');
        const remove = options?.querySelector('a.sortremove');
        const priority = options?.querySelector('.sortpriority');
        const column = primary.textContent.trim();
        const sorted = header.classList.contains('sorted');
        const ascending = header.classList.contains('ascending');
        const next = sorted && ascending
            ? label('novaSortDescending', 'Sort descending')
            : label('novaSortAscending', 'Sort ascending');
        const state = sorted ? [
            ascending ? label('novaAscending', 'Ascending') : label('novaDescending', 'Descending'),
            priority?.getAttribute('title'),
        ].filter(Boolean).join('; ') : '';
        const describe = (link, action) => {
            if (!link) return;
            const description = [column, state, action].filter(Boolean).join('. ');
            if (!link.hasAttribute('aria-label')) link.setAttribute('aria-label', description);
            if (!link.hasAttribute('title')) link.title = description;
        };
        describe(primary, `${next}. ${label('novaSortPrimary', 'Make primary sort')}`);
        describe(toggle, next);
        describe(remove, remove?.title || label('novaSortRemove', 'Remove from sorting'));
        // aria-sort describes one primary column; secondary directions and
        // priorities remain available in the links' accessible names.
        if (sorted && (priority ? priority.textContent.trim() === '1' : sortedHeaders.length === 1)
            && !header.hasAttribute('aria-sort')) {
            header.setAttribute('aria-sort', ascending ? 'ascending' : 'descending');
        }
        const heading = document.createElement('div');
        heading.className = 'nova-sort-heading';
        if (column.length > 20) heading.classList.add('nova-sort-heading--long');
        text.before(heading);
        heading.append(text);
        if (options) heading.append(options);
    });

    const workbench = document.body.classList.contains('nova-list-workbench');
    if (workbench) {
        // Django 5.2/6.0 render native object tools outside the title. Django
        // 6.1 aligns them itself. Move only the direct legacy list, never a menu.
        const title = document.querySelector('#content > .nova-list-heading');
        const tools = document.querySelector('#content > .object-tools, #content > #content-main > .object-tools');
        if (title && tools) title.append(tools);
        changelist.classList.add('nova-filter-band');
    }

    const refreshScrollbars = [];
    const filter = changelist.querySelector('#changelist-filter');
    let controls = changelist.querySelector('[data-nova-print-tool]');
    if (!controls && filter) {
        controls = document.createElement('div');
        controls.className = 'nova-changelist-controls';
    }
    let toolbar = changelist.querySelector('#toolbar');
    const nativeForm = changelist.querySelector('#changelist-form');
    if (!toolbar && workbench && controls && nativeForm) {
        toolbar = document.createElement('div');
        toolbar.id = 'toolbar';
        nativeForm.before(toolbar);
    }
    if (controls) {
        if (toolbar) toolbar.append(controls);
        else changelist.before(controls);
    }
    if (filter) {
        const toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'nova-filter-toggle';
        toggle.setAttribute('aria-controls', filter.id);
        controls.prepend(toggle);
        controls.hidden = false;
        // On an opted-in list, place the real filters under the search band,
        // outside both GET and POST forms. Keep a native sidebar without JS.
        // Some hosts wrap their extension filters in another form. Do not
        // change ownership of any control in those non-native arrangements.
        const inlineFilter = toolbar && workbench && !filter.closest('form') && !toolbar.closest('form');
        const activeLabel = changelist.querySelector('[data-nova-workbench-active]');
        if (inlineFilter) {
            toolbar.after(filter);
            toggle.classList.toggle('nova-filter-toggle--active', Boolean(activeLabel));
        }
        // Offer a compact desktop picker only for a single native choice list.
        // Navigation uses the exact links produced by Django, including preserved filters.
        const groups = filter.querySelectorAll('details[data-filter-title]');
        const group = groups.length === 1 ? groups[0] : null;
        const choices = group?.querySelectorAll('li a[href]');
        let quickFilter;
        if (!inlineFilter && toolbar && choices?.length && window.matchMedia('(min-width: 1025px)').matches) {
            quickFilter = document.createElement('label');
            quickFilter.className = 'nova-quick-filter';
            quickFilter.append(group.dataset.filterTitle);
            const select = document.createElement('select');
            for (const link of choices) {
                const option = new Option(link.textContent.trim(), link.href);
                option.selected = link.parentElement.classList.contains('selected');
                select.add(option);
            }
            select.addEventListener('change', () => window.location.assign(select.value));
            quickFilter.append(select);
            controls.before(quickFilter);
        }
        const storageKey = `nova.changelist.filters:${window.location.pathname}`;
        const setCollapsed = (collapsed) => {
            if (collapsed && filter.contains(document.activeElement)) toggle.focus();
            filter.hidden = collapsed;
            if (quickFilter) quickFilter.hidden = !collapsed;
            changelist.classList.toggle('nova-filters-collapsed', collapsed);
            toggle.setAttribute('aria-expanded', String(!collapsed));
            toggle.textContent = collapsed
                ? label('novaShowFilters', 'Show filters')
                : label('novaHideFilters', 'Hide filters');
            if (inlineFilter && activeLabel) toggle.append(document.createTextNode(` · ${activeLabel.textContent.trim()}`));
            refreshScrollbars.forEach(refresh => refresh());
        };
        let collapsed = filter.hidden || Boolean(quickFilter) || Boolean(inlineFilter);
        try {
            const saved = window.sessionStorage.getItem(storageKey);
            if (saved === '1' || saved === '0') collapsed = saved === '1';
        } catch (_) { /* Storage is optional; the current page remains usable. */ }
        setCollapsed(collapsed);
        if (inlineFilter) filter.addEventListener('keydown', event => {
            if (event.key === 'Escape' && !filter.hidden) {
                event.preventDefault();
                toggle.click();
            }
        });
        toggle.addEventListener('click', () => {
            setCollapsed(!filter.hidden);
            try { window.sessionStorage.setItem(storageKey, filter.hidden ? '1' : '0'); }
            catch (_) { /* Private/blocked storage must not disable the control. */ }
        });
    }

    changelist.querySelectorAll('.results').forEach((results, index) => {
        const table = results.querySelector('table');
        if (!table) return;
        if (!results.id) {
            let id = `nova-results-${index + 1}`;
            while (document.getElementById(id)) id += '-scroll';
            results.id = id;
        }
        const tools = document.createElement('div');
        tools.className = 'nova-results-scroll-tools';
        tools.hidden = true;
        const button = (className, name, fallback, glyph) => {
            const control = document.createElement('button');
            control.type = 'button';
            control.className = `nova-results-scroll-button ${className}`;
            control.setAttribute('aria-label', label(name, fallback));
            control.setAttribute('aria-controls', results.id);
            control.textContent = glyph;
            return control;
        };
        const left = button('nova-results-scroll-left', 'novaScrollLeft', 'Scroll table left', '←');
        const right = button('nova-results-scroll-right', 'novaScrollRight', 'Scroll table right', '→');
        const scrollbar = document.createElement('input');
        scrollbar.type = 'range';
        scrollbar.className = 'nova-results-scrollbar';
        scrollbar.min = '0';
        scrollbar.max = '0';
        scrollbar.step = '1';
        scrollbar.value = '0';
        scrollbar.setAttribute('aria-label', label('novaScrollTable', 'Scroll table horizontally'));
        scrollbar.setAttribute('aria-controls', results.id);
        tools.append(left, scrollbar, right);
        results.before(tools);

        let maximum = 0;
        let rtl = false;
        const limits = () => rtl ? [-maximum, 0] : [0, maximum];
        const updateControls = () => {
            const [minimum, max] = limits();
            const offset = Math.max(minimum, Math.min(max, results.scrollLeft));
            scrollbar.value = String(rtl ? -offset : offset);
            left.disabled = offset <= minimum + 1;
            right.disabled = offset >= max - 1;
        };
        const scrollTo = position => {
            const [minimum, max] = limits();
            results.scrollLeft = Math.max(minimum, Math.min(max, position));
            updateControls();
        };
        const refresh = () => {
            maximum = Math.max(0, results.scrollWidth - results.clientWidth);
            rtl = window.getComputedStyle(results).direction === 'rtl';
            scrollbar.dir = rtl ? 'rtl' : 'ltr';
            const hidden = maximum <= 1 || results.clientWidth === 0;
            if (hidden && tools.contains(document.activeElement)) {
                if (!results.hasAttribute('tabindex')) results.tabIndex = -1;
                results.focus({preventScroll: true});
            }
            tools.hidden = hidden;
            scrollbar.disabled = hidden;
            scrollbar.max = String(maximum);
            scrollTo(results.scrollLeft);
        };
        const applySlider = () => scrollTo((rtl ? -1 : 1) * scrollbar.valueAsNumber);
        scrollbar.addEventListener('input', applySlider);
        scrollbar.addEventListener('change', applySlider);
        results.addEventListener('scroll', updateControls, {passive: true});
        const page = () => Math.max(120, results.clientWidth * 0.75);
        left.addEventListener('click', () => scrollTo(results.scrollLeft - page()));
        right.addEventListener('click', () => scrollTo(results.scrollLeft + page()));
        scrollbar.addEventListener('keydown', event => {
            if (event.target !== scrollbar || event.altKey || event.ctrlKey || event.metaKey) return;
            const positions = {
                ArrowLeft: results.scrollLeft - 40,
                ArrowRight: results.scrollLeft + 40,
                Home: 0,
                End: rtl ? -maximum : maximum,
            };
            if (!(event.key in positions)) return;
            event.preventDefault();
            scrollTo(positions[event.key]);
        });
        if (window.ResizeObserver) {
            const observer = new ResizeObserver(refresh);
            observer.observe(results);
            observer.observe(table);
        }
        window.addEventListener('resize', refresh, {passive: true});
        refreshScrollbars.push(refresh);
        refresh();
    });
})();
