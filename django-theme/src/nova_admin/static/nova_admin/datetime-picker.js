'use strict';
(() => {
    const template = document.getElementById('nova-datetime-picker');
    const form = template?.closest('form');
    const shortcuts = window.DateTimeShortcuts;
    if (!form || !window.Calendar || !shortcuts || !window.HTMLDialogElement?.prototype.showModal) return;

    const localizedDateFormat = get_format('DATE_INPUT_FORMATS')[0];
    const timeFormat = get_format('TIME_INPUT_FORMATS')[0];
    let pickerCount = 0;

    function enhance(date) {
        if (date.closest('.empty-form, .nova-datetime-source')) return;
        const split = date.closest('p.datetime');
        const widget = split || date.closest('p.date') || date;
        const time = split?.querySelector('input.vTimeField');
        if (split && !time) return;
        const sources = time ? [date, time] : [date];
        if (sources.some(input => input.readOnly || input.matches(':disabled'))) return;
        const nativeDate = date.type === 'date' ? date.cloneNode() : null;
        const dateFormat = nativeDate ? '%Y-%m-%d' : localizedDateFormat;

        const picker = template.content.cloneNode(true);
        const trigger = picker.querySelector('.nova-datetime-trigger');
        const value = trigger.querySelector('span');
        const dialog = picker.querySelector('dialog');
        const [dateDraft, timeDraft] = dialog.querySelectorAll('input');
        const fields = time ? [[date, dateDraft], [time, timeDraft]] : [[date, dateDraft]];
        const month = dialog.querySelector('.calendar');
        const id = 'nova-datetime-' + ++pickerCount;
        const label = time ? widget.closest('.fieldBox, .form-row')?.querySelector('legend, label') : date.labels[0];
        const placeholder = time ? value.textContent : gettext('Choose a Date');
        const presets = dialog.querySelector('.nova-date-presets');
        if (nativeDate) dateDraft.placeholder = 'YYYY-MM-DD';
        if (time) {
            presets.remove();
        } else {
            dialog.setAttribute('aria-label', placeholder);
            dialog.querySelector('h2').textContent = placeholder;
            timeDraft.closest('label').remove();
            dialog.querySelector('[data-now]').remove();
            const dayLabels = [gettext('Yesterday'), gettext('Today'), gettext('Tomorrow')];
            presets.querySelectorAll('button').forEach((button, index) => {
                button.textContent = dayLabels[index];
            });
        }
        const clear = dialog.querySelector('[data-clear]');
        trigger.id = id;
        dialog.id = id + '-dialog';
        month.id = id + '-calendar';
        trigger.setAttribute('aria-controls', dialog.id);
        if (label?.htmlFor) label.htmlFor = trigger.id;
        if (!time && date.hasAttribute('aria-describedby')) {
            trigger.setAttribute('aria-describedby', date.getAttribute('aria-describedby'));
        }
        clear.hidden = sources.some(input => input.required);
        if (sources.some(input => input.getAttribute('aria-invalid') === 'true')) {
            trigger.setAttribute('aria-invalid', 'true');
        }

        function updateDisplay() {
            value.textContent = sources.map(input => input.value).filter(Boolean).join(' ') || placeholder;
            if (label) trigger.setAttribute('aria-label', label.textContent.trim() + ' ' + value.textContent);
        }

        function showMonth() {
            dateDraft.setCustomValidity('');
            const selected = dateDraft.value.strptime(dateFormat);
            const now = shortcuts.now();
            calendar.selected = Number.isNaN(selected.getTime()) ? undefined : selected;
            calendar.drawDate(
                calendar.selected ? selected.getUTCMonth() + 1 : now.getMonth() + 1,
                calendar.selected ? selected.getUTCFullYear() : now.getFullYear(),
            );
        }

        const calendar = new window.Calendar(month.id, (year, monthNumber, day) => {
            const chosen = new Date();
            chosen.setFullYear(year, monthNumber - 1, Number(day));
            dateDraft.value = chosen.strftime(dateFormat);
            showMonth();
            month.querySelector('.selected a')?.focus();
        });

        function apply() {
            if (nativeDate) {
                const value = dateDraft.value.trim();
                nativeDate.value = value;
                const isoDate = value === '' || /^\d{4}-\d{2}-\d{2}$/.test(value);
                dateDraft.setCustomValidity(isoDate && nativeDate.value === value ? nativeDate.validationMessage : template.dataset.invalidDate);
                if (!dateDraft.reportValidity()) return;
                dateDraft.value = value;
            }
            const changes = fields.filter(([source, draft]) => source.value !== draft.value);
            for (const [source, draft] of changes) source.value = draft.value;
            for (const [source] of changes) {
                source.dispatchEvent(new Event('input', {bubbles: true}));
                source.dispatchEvent(new Event('change', {bubbles: true}));
            }
            updateDisplay();
            dialog.close();
        }

        widget.before(picker);
        widget.classList.add('nova-datetime-source');
        date.classList.remove('vDateField');
        time?.classList.remove('vTimeField');
        if (widget === date && date.nextElementSibling?.matches('.datetimeshortcuts')) date.nextElementSibling.remove();
        widget.hidden = true;
        updateDisplay();

        trigger.addEventListener('click', () => {
            for (const [source, draft] of fields) draft.value = source.value;
            showMonth();
            dialog.showModal();
        });
        dialog.addEventListener('close', () => trigger.focus());
        if (nativeDate) {
            dateDraft.addEventListener('input', () => {
                dateDraft.setCustomValidity('');
                nativeDate.value = dateDraft.value.trim();
                if (nativeDate.value && nativeDate.validity.valid) showMonth();
            });
        } else {
            dateDraft.addEventListener('change', showMonth);
        }
        dialog.querySelector('[data-month="-1"]').addEventListener('click', () => calendar.drawPreviousMonth());
        dialog.querySelector('[data-month="1"]').addEventListener('click', () => calendar.drawNextMonth());
        dialog.querySelectorAll('[data-now], [data-day]').forEach(button => {
            button.addEventListener('click', () => {
                const now = shortcuts.now();
                const offset = Number(button.dataset.day);
                if (offset) now.setDate(now.getDate() + offset);
                dateDraft.value = now.strftime(dateFormat);
                if (time) timeDraft.value = now.strftime(timeFormat);
                showMonth();
            });
        });
        clear.addEventListener('click', () => {
            for (const [, draft] of fields) draft.value = '';
            showMonth();
        });
        dialog.querySelector('[data-cancel]').addEventListener('click', () => dialog.close());
        dialog.querySelector('[data-apply]').addEventListener('click', apply);
        dialog.addEventListener('keydown', event => {
            if (event.key === 'Enter' && event.target.matches('input') && !event.isComposing) {
                event.preventDefault();
                apply();
            }
        });
        for (const source of sources) source.addEventListener('change', updateDisplay);
        form.addEventListener('reset', () => setTimeout(updateDisplay));
    }

    const dateFields = 'input.vDateField[type=text], input[type=date][data-nova-date-picker]';
    form.querySelectorAll(dateFields).forEach(enhance);
    form.addEventListener('formset:added', event => event.target.querySelectorAll(dateFields).forEach(enhance));
})();
