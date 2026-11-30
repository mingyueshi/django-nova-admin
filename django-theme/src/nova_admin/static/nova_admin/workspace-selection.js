/* Manual ID selection within one filtered workspace list. The server owns the action. */
'use strict';
for (const form of document.querySelectorAll('form[data-nova-selection]')) {
    const rows = [...form.querySelectorAll('input[type=checkbox][name=selected]:enabled')];
    const all = form.querySelector('[data-select-page]');
    const clear = form.querySelector('[data-clear-selection]');
    const count = form.querySelector('[data-selection-count]');
    if (!all || !clear || !count) continue;
    const links = [...form.querySelectorAll('a[rel=prev], a[rel=next], a[data-selection-link]')];
    function sync() {
        const ids = new FormData(form).getAll('selected');
        const checked = rows.filter(box => box.checked).length;
        all.checked = rows.length > 0 && checked === rows.length;
        all.indeterminate = checked > 0 && checked < rows.length;
        clear.hidden = !ids.length;
        count.textContent = String(ids.length);
        for (const button of form.querySelectorAll('[data-selection-action]')) button.disabled = !ids.length;
        for (const link of links) {
            const url = new URL(link.href);
            if (ids.length) url.searchParams.set('picked', ids.join(','));
            else url.searchParams.delete('picked');
            link.href = url.href;
        }
    }
    all.hidden = false;
    count.parentElement.hidden = false;
    all.addEventListener('change', () => {
        for (const box of rows) box.checked = all.checked;
        sync();
    });
    clear.addEventListener('click', () => {
        for (const box of rows) box.checked = false;
        for (const input of form.querySelectorAll('input[type=hidden][name=selected]')) input.remove();
        all.focus();
        sync();
    });
    form.addEventListener('change', event => {
        if (rows.includes(event.target)) sync();
    });
    window.addEventListener('pageshow', sync);
    sync();
}
