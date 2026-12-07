'use strict';
(() => {
    const optionsLabel = document.currentScript.dataset.options;
    document.addEventListener('DOMContentLoaded', () => {
        const sidebar = document.querySelector('#nav-sidebar');
        const container = sidebar?.closest('#container');
        // Use the host's rendered names, including labels in the native Django menu.
        const labels = document.querySelectorAll(
            '#branding .nova-brand-name, #nav-sidebar :is(.nova-nav-label, .nova-nav-model-label, .nova-nav-home > span, .module caption .section, .module th[scope=row])'
        );
        for (const label of labels) {
            if (!label.hasAttribute('title')) label.title = label.textContent.trim();
        }
        if (container) {
            const desktop = window.matchMedia('(min-width: 768px)');
            const brand = sidebar.classList.contains('nova-navigation') && container.querySelector('#branding .nova-brand-name');
            const measureSidebar = () => {
                if (!desktop.matches) return;
                // Closed and filtered names don't contribute to normal intrinsic layout.
                // Measure one inert copy so opening or filtering the real menu keeps the same width.
                const probe = sidebar.cloneNode(true);
                probe.inert = true;
                probe.hidden = false;
                probe.removeAttribute('data-nova-nav-rail');
                probe.setAttribute('aria-hidden', 'true');
                probe.setAttribute('data-nova-measure', '');
                probe.style.cssText = 'position:fixed;inset:0 auto auto 0;display:block;visibility:hidden;inline-size:max-content;max-block-size:none;overflow:clip;margin:0';
                for (const entry of probe.querySelectorAll('details, tbody tr')) {
                    if (entry.tagName === 'DETAILS') entry.open = true;
                    entry.hidden = false;
                    entry.style.display = '';
                }
                sidebar.after(probe);
                let width = probe.getBoundingClientRect().width;
                probe.remove();
                if (brand) {
                    const padding = getComputedStyle(brand.closest('#branding'));
                    const linkWidth = (brand.closest('a') || brand).getBoundingClientRect().width;
                    width = Math.max(width, linkWidth + brand.scrollWidth - brand.clientWidth
                        + parseFloat(padding.paddingInlineStart) + parseFloat(padding.paddingInlineEnd));
                }
                container.style.setProperty('--nova-nav-content-width', Math.ceil(width) + 'px');
            };
            sidebar.addEventListener('nova:navigation-layout', measureSidebar);
            measureSidebar();
            desktop.addEventListener('change', measureSidebar);
            window.matchMedia('(min-width: 1025px)').addEventListener('change', measureSidebar);
            if (document.fonts?.status === 'loading') document.fonts.ready.then(measureSidebar);
            const logo = brand && document.querySelector('#branding .nova-brand-logo');
            if (logo && !logo.complete) logo.addEventListener('load', measureSidebar, {once: true});
        }
        const headerTools = document.querySelector('#header .nova-user-tools');
        const trail = document.querySelector('#container > nav > .breadcrumbs')?.parentElement;
        if (headerTools && trail && document.querySelector('#nav-sidebar.nova-navigation')) {
            const originalPosition = document.createComment('breadcrumb position');
            trail.before(originalPosition);
            const desktop = window.matchMedia('(min-width: 1200px)');
            const placeTrail = () => {
                if (desktop.matches) headerTools.prepend(trail);
                else originalPosition.after(trail);
            };
            placeTrail();
            desktop.addEventListener('change', placeTrail);
        }
        const toolbar = document.querySelector('#changelist #toolbar');
        const controls = toolbar?.querySelector('.nova-changelist-controls');
        const print = controls?.querySelector('[data-nova-print]:not([hidden])');
        const columns = document.querySelector('#changelist .nova-columns:not([hidden])');
        const help = document.querySelector('#changelist [data-nova-list-help]');
        if (toolbar && (print || columns || help)) {
            const menu = document.createElement('details');
            menu.className = 'nova-menu nova-list-options';
            const summary = document.createElement('summary');
            summary.textContent = optionsLabel;
            const panel = document.createElement('div');
            panel.className = 'nova-menu__panel';
            for (const tool of [columns, print, help]) {
                if (tool) panel.append(tool);
            }
            menu.append(summary, panel);
            (controls || toolbar).append(menu);
        }
        const menus = [...document.querySelectorAll('details.nova-menu, details.nova-appearance')];
        for (const menu of menus) {
            // Native filters.js also observes details. These disclosures are transient.
            menu.addEventListener('toggle', event => {
                if (event.target !== menu) return;
                event.stopImmediatePropagation();
                if (menu.open) for (const other of menus) if (other !== menu) other.open = false;
            }, {capture: true});
            menu.addEventListener('keydown', event => {
                if (event.key === 'Escape' && menu.open && !event.defaultPrevented) {
                    menu.open = false;
                    menu.querySelector('summary').focus();
                }
            });
        }
        document.addEventListener('click', event => {
            for (const menu of menus) if (menu.open && !menu.contains(event.target)) menu.open = false;
        });
    });
})();
