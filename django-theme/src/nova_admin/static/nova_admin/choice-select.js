'use strict';
(() => {
    // Reuse Django's instance on pages with autocomplete media. The fallback
    // uses Django's bundled assets without changing the host's jQuery globals.
    const bundled = window.jQuery?.noConflict(true);
    const django = window.django?.jQuery;
    const $ = django?.fn.select2 ? django : bundled;
    if (!$?.fn.select2 || !document.body.classList.contains('nova-admin')) return;
    if (window.matchMedia('(forced-colors: active)').matches) return;

    const selector = 'select:not([multiple], [size]:not([size="1"]), [hidden], [name*="__prefix__"], '
        + '[data-nova-choice-native], .admin-autocomplete, .select2-hidden-accessible)';
    const SelectAdapter = $.fn.select2.amd.require('select2/data/select');
    let labelIndex = 0;

    class ChoiceAdapter extends SelectAdapter {
        select(data) {
            // Dispatch real form events so both Django and native listeners see
            // the same input and change events as with a platform select.
            const select = this.$element[0];
            if (data.element.selected) return;
            data.selected = true;
            data.element.selected = true;
            select.dispatchEvent(new Event('input', {bubbles: true}));
            select.dispatchEvent(new Event('change', {bubbles: true}));
        }
    }

    function enhance(select) {
        if (select.closest('.empty-form') || getComputedStyle(select).display === 'none') return;
        if (select.matches(':disabled') && !select.disabled) return;

        const source = $(select);
        const disclosure = select.closest('dialog, details.nova-menu, details.nova-appearance');
        source.select2({
            theme: 'admin-autocomplete',
            width: select.closest('.nova-theme-switcher') ? '100%' : 'resolve',
            minimumResultsForSearch: 12,
            dropdownParent: $(disclosure || document.body),
            dropdownCssClass: 'nova-choice-dropdown',
            dataAdapter: ChoiceAdapter,
        });

        const container = select.nextElementSibling;
        container.classList.add('nova-choice-control');
        const control = container.querySelector('.select2-selection');
        const labels = Array.from(select.labels);
        const labelledBy = select.getAttribute('aria-labelledby');
        const ariaLabel = select.getAttribute('aria-label');
        if (labelledBy || labels.length) {
            for (const label of labels) label.id ||= `nova-choice-label-${++labelIndex}`;
            control.setAttribute('aria-labelledby', labelledBy || labels.map(label => label.id).join(' '));
        }
        if (ariaLabel && !labelledBy) {
            control.removeAttribute('aria-labelledby');
            control.setAttribute('aria-label', ariaLabel);
        }
        for (const label of labels) {
            label.addEventListener('click', event => {
                if (event.defaultPrevented || event.target.closest('a[href], button, input, select, textarea')) return;
                // The label can wrap both selects. Stop it forwarding the click
                // to the native picker after Select2 handles the visible control.
                event.preventDefault();
                if (!container.contains(event.target) && !select.matches(':disabled')) control.focus();
            });
        }
        for (const attribute of ['aria-describedby', 'aria-invalid']) {
            if (select.hasAttribute(attribute)) control.setAttribute(attribute, select.getAttribute(attribute));
        }
        if (select.required) control.setAttribute('aria-required', 'true');
        select.addEventListener('focus', () => control.focus());
        select.addEventListener('invalid', () => control.setAttribute('aria-invalid', 'true'));
        select.addEventListener('change', () => {
            if (select.validity.valid && !select.hasAttribute('aria-invalid')) control.removeAttribute('aria-invalid');
        });

        if (django && django !== $) {
            // Related-object popups also update selects through Django's jQuery.
            django(select).on('change.novaChoice', event => {
                if (!event.originalEvent) source.trigger('change.select2');
            });
        }
    }

    function enhanceChoices(root) {
        for (const select of root.querySelectorAll(selector)) enhance(select);
    }

    document.addEventListener('DOMContentLoaded', () => enhanceChoices(document.body));
    document.addEventListener('formset:added', event => enhanceChoices(event.target));
    document.addEventListener('reset', event => {
        const form = event.target;
        setTimeout(() => {
            for (const control of form.elements) {
                if (control.nextElementSibling?.classList.contains('nova-choice-control')) {
                    $(control).trigger('change.select2');
                }
            }
        });
    });
})();
