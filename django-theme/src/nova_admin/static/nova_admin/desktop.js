'use strict';
(() => {
    const optionsLabel = document.currentScript.dataset.options;
    document.addEventListener('DOMContentLoaded', () => {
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
