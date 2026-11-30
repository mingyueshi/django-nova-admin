'use strict';
(() => {
    const draft = document.querySelector('[data-studio-draft]');
    function trackEdits(form, snapshot) {
        const initial = snapshot();
        const feedback = form.querySelector('[data-edit-status]');
        const hasErrors = Boolean(form.querySelector('.studio-error-summary'));
        const update = () => {
            const message = hasErrors || snapshot() !== initial ? '有未保存的修改' : '';
            if (feedback.textContent !== message) feedback.textContent = message;
        };
        form.addEventListener('input', update);
        update();
        return update;
    }
    if (draft) {
        const card = document.querySelector('[data-studio-card]');
        function preview() {
            const fields = draft.elements;
            card.querySelector('[data-card-title]').textContent = fields.title.value.trim() || '待填写标题';
            card.querySelector('[data-card-description]').textContent = fields.description.value;
            card.querySelector('[data-card-sample]').textContent = fields.sample.selectedOptions[0]?.textContent || '';
            for (const image of card.querySelectorAll('[data-sample]')) image.hidden = image.dataset.sample !== fields.sample.value;
            const channels = Array.from(draft.querySelectorAll('[name=channels]:checked'), input => input.labels[0].textContent.trim());
            document.querySelector('[data-card-channels]').textContent = channels.join('、') || '待选择';
            document.querySelector('[data-card-period]').textContent = [fields.start.value || '待定', fields.end.value || '待定'].join(' — ');
        }
        draft.addEventListener('input', preview);
        preview();
        trackEdits(draft, () => JSON.stringify([...new FormData(draft)]));
    }
    const budget = document.querySelector('[data-studio-budget]');
    if (budget) {
        const rows = [...budget.querySelectorAll('[data-cost-line]')];
        const add = budget.querySelector('[data-add-line]');
        const field = (row, name) => row.querySelector('input[name$="-' + name + '"]');
        const money = new Intl.NumberFormat(document.documentElement.lang || 'zh-CN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
        function calculate() {
            let cents = 0, count = 0, complete = true;
            for (const row of rows) {
                if (row.hidden) continue;
                const qty = field(row, 'quantity'), price = field(row, 'price');
                const name = field(row, 'item').value.trim();
                const priceText = price.value;
                const valid = name && Number.isInteger(qty.valueAsNumber) && qty.valueAsNumber >= 1 && qty.valueAsNumber <= 999
                    && priceText && price.validity.valid && price.valueAsNumber >= 0 && price.valueAsNumber <= 999999.99;
                const subtotal = valid ? Math.round(price.valueAsNumber * 100) * qty.valueAsNumber : null;
                row.querySelector('output').value = valid ? money.format(subtotal / 100) : '—';
                if (name || qty.value || priceText || qty.validity.badInput || price.validity.badInput) {
                    count++;
                    if (valid) cents += subtotal;
                    else complete = false;
                }
            }
            budget.querySelector('[data-budget-total]').textContent = complete ? money.format(cents / 100) : '—';
            budget.querySelector('[data-budget-count]').textContent = count + ' 项';
            add.disabled = rows.every(row => !row.hidden);
        }
        for (const row of rows) {
            const deletion = field(row, 'DELETE');
            row.hidden = deletion.checked || (!row.querySelector('.errorlist') && !['item','quantity','price'].some(k => field(row, k).value));
            deletion.closest('label').hidden = true;
            const remove = row.querySelector('[data-remove-line]');
            remove.hidden = false;
            remove.addEventListener('click', () => {
                deletion.checked = true;
                row.hidden = true;
                calculate();
                updateStatus();
                add.focus();
            });
        }
        add.hidden = false;
        const updateStatus = trackEdits(budget, () => JSON.stringify(rows
            .filter(row => !field(row, 'DELETE').checked)
            .map(row => ['item','quantity','price'].map(key => field(row, key).value))
            .filter(values => values.some(Boolean))));
        add.addEventListener('click', () => {
            const row = rows.find(item => item.hidden);
            if (!row) return;
            field(row, 'DELETE').checked = false;
            for (const key of ['item','quantity','price']) field(row, key).value = '';
            row.hidden = false;
            field(row, 'item').focus();
            calculate();
            updateStatus();
        });
        budget.addEventListener('input', calculate);
        calculate();
    }
    document.querySelector('.studio-error-summary')?.focus();
})();
