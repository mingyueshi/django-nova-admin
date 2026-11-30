/* Compose the default product row from cells Django already authorized and rendered.
   Custom column orders and active SKU sorts keep their independent columns. */
'use strict';
(() => {
    const search = document.querySelector('body.nova-list-workbench #searchbar');
    if (search && !search.disabled && !search.readOnly && search.placeholder === '搜索商品名称或 SKU，输入 #ID 精确定位') {
        search.placeholder = '商品名称 / SKU / #ID';
    }
    const shell = document.querySelector('body.nova-list-workbench #changelist.nova-filter-band');
    const resultsLabel = shell?.querySelector('[data-catalog-desk-results]');
    const toolbar = shell?.querySelector('#toolbar');
    if (resultsLabel && toolbar && !toolbar.contains(resultsLabel)) toolbar.before(resultsLabel);
    const table = document.querySelector('body.nova-admin #result_list');
    if (!table) return;
    for (const cell of table.querySelectorAll('td.field-price')) {
        if (!cell.children.length && /^[\d.,\s]+$/.test(cell.textContent)) cell.prepend('¥');
    }
    for (const icon of table.querySelectorAll('.field-featured > img[alt="True"], .field-featured > img[alt="False"]')) {
        const enabled = icon.alt === 'True';
        const state = document.createElement('span');
        state.className = enabled ? 'nova-featured-state is-enabled' : 'nova-featured-state';
        state.textContent = enabled ? '已开启' : '已关闭';
        icon.replaceWith(state);
    }
    const nameHeader = table.querySelector('.column-name .nova-sort-heading');
    const skuHeader = table.querySelector('.column-sku');
    const skuSort = skuHeader?.querySelector('.text a');
    if (!nameHeader || !skuSort || skuHeader.classList.contains('sorted') || !table.tBodies.length) return;

    const records = [];
    for (const row of table.tBodies[0].rows) {
        if (row.cells.length === 1 && row.cells[0].hasAttribute('colspan')) continue;
        const name = row.querySelector('.field-name > a');
        const media = row.querySelector('.field-image_thumbnail .nova-media-thumb');
        const sku = row.querySelector('.field-sku');
        if (!name || !sku || !media) return;
        records.push({name, media, sku});
    }
    for (const {name, media, sku} of records) {
        const identity = document.createElement('span');
        identity.className = 'nova-record-identity';
        const title = document.createElement('strong');
        title.append(...name.childNodes);
        const code = document.createElement('small');
        code.textContent = ' ' + sku.textContent.trim();
        identity.append(title, code);
        const thumbnail = media.cloneNode(true);
        thumbnail.setAttribute('aria-hidden', 'true');
        name.append(thumbnail, identity);
    }
    const sort = skuSort.cloneNode(true);
    sort.classList.add('nova-identity-sort');
    nameHeader.append(sort);

    function syncIdentity() {
        const columns = table.tHead.rows[0];
        const name = columns.querySelector('.column-name');
        const thumb = columns.querySelector('.column-image_thumbnail');
        const sku = columns.querySelector('.column-sku');
        const adjacent = name && thumb && sku && name.nextElementSibling === thumb && thumb.nextElementSibling === sku;
        table.classList.toggle('nova-product-identity', Boolean(adjacent)
            && !thumb.hasAttribute('data-nova-column-hidden') && !sku.hasAttribute('data-nova-column-hidden'));
    }
    table.addEventListener('nova:columns-changed', syncIdentity, {capture: true});
    table.dispatchEvent(new Event('nova:columns-changed'));
})();
