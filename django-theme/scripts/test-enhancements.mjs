import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {testColumns} from './test-columns.mjs';
const require = createRequire(import.meta.url);
const {JSDOM} = require('jsdom');
const script = readFileSync(new URL('../src/nova_admin/static/nova_admin/enhancements.js', import.meta.url), 'utf8');
let count = 0;
function run(label, {body = 'nova-admin', attrs = '', help = '', fallback = 'Search records…'} = {}, check) {
    const dom = new JSDOM(`<body class="${body}"><script data-nova-search-placeholder="${fallback}"></script><form id="changelist-search" method="get"><label for="searchbar">Search</label><input id="searchbar" name="q" value="kept" aria-describedby="searchbar_helptext" ${attrs}><div id="searchbar_helptext">${help}</div></form></body>`, {runScripts:'outside-only'});
    try {dom.window.eval(script); check(dom.window.document); count++; console.log('PASS', label);} finally {dom.window.close();}
}
run('ModelAdmin help becomes a placeholder without replacing visible help', {help:'Search SKU or title'}, d => {assert.equal(d.querySelector('input').placeholder,'Search SKU or title'); assert.equal(d.querySelector('#searchbar_helptext').textContent,'Search SKU or title');});
run('Localized fallback works', {fallback:'搜索记录…'}, d => assert.equal(d.querySelector('input').placeholder,'搜索记录…'));
run('Existing placeholder is preserved', {attrs:'placeholder="Custom search"'}, d => assert.equal(d.querySelector('input').placeholder,'Custom search'));
run('Explicit empty placeholder is preserved', {attrs:'placeholder=""'}, d => assert.equal(d.querySelector('input').placeholder,''));
run('Native mode is untouched', {body:''}, d => assert.equal(d.querySelector('input').hasAttribute('placeholder'),false));
run('Disabled input is untouched', {attrs:'disabled'}, d => assert.equal(d.querySelector('input').hasAttribute('placeholder'),false));
run('Readonly input is untouched', {attrs:'readonly'}, d => assert.equal(d.querySelector('input').hasAttribute('placeholder'),false));
run('Form values and label semantics are unchanged', {}, d => {assert.equal(d.querySelector('input').value,'kept');assert.equal(d.querySelector('input').name,'q');assert.equal(d.querySelector('form').method,'get');assert.equal(d.querySelector('label').htmlFor,'searchbar');assert.equal(d.querySelector('input').getAttribute('aria-describedby'),'searchbar_helptext');});


function changelist({structure = 'external', body = 'nova-admin', filter = true, table = true, toolbar = true, print = false,
    evaluate = true, saved = null, storageFails = false, writeFails = false,
    resizeObserver = true, rtl = false, resultId = '', viewport = 320, width = 1000,
    filterGroups = 0, active = false, editable = false, desktop = true,
    dateHierarchy = false, dateExtension = '', dateField = 'starts_on', dateSummary = '以 专题开始日期',
    pathname = '/admin/catalog/product/'} = {}) {
    const groups = Array.from({length: filterGroups}, (_, index) => `<details data-filter-title="${index ? 'Category' : 'Status'}" ${index ? '' : 'open'}>
        <summary>By ${index ? 'category' : 'status'}</summary><ul>
        <li><a href="?q=kept&category=2&o=-1">All</a></li>
        <li class="selected"><a href="?q=kept&category=2&status=active&o=-1">Active (3)</a></li>
        <li><a href="?q=kept&category=2&status=draft&o=-1">Draft (2)</a></li></ul></details>`).join('');
    const filterLinks = filterGroups ? `<div id="changelist-filter-extra-actions"><h3><a class="viewlink" href="?q=kept&category=2&status=active&o=-1&_facets=True">Show counts</a></h3>
        <h3><a class="hidelink" href="?q=kept&category=2&status=active&o=-1">Hide counts</a></h3>
        <h3><a data-test-clear href="?q=kept&o=-1">Clear all filters</a></h3></div>` : '';
    const filterHtml = filter ? `<${structure === 'internal' ? 'search' : 'nav'} id="changelist-filter"><h2>Filters</h2><a href="?q=kept&status=active">Active</a>${filterLinks}${groups}<form id="filter-choice" method="get"><input name="status" value="active"></form></${structure === 'internal' ? 'search' : 'nav'}>` : '';
    const search = '<form id="changelist-search" method="get"><label for="searchbar">Search</label><input id="searchbar" name="q" value="kept"><input type="hidden" name="category" value="2"></form>';
    const management = editable ? '<input type="hidden" name="form-TOTAL_FORMS" value="1"><input type="hidden" name="form-INITIAL_FORMS" value="1"><input type="hidden" name="form-MAX_NUM_FORMS" value="1000">' : '';
    const fields = editable ? '<input type="hidden" name="form-0-id" value="3"><input type="number" name="form-0-stock" value="7"><input type="checkbox" name="form-0-featured" checked>' : 'Record';
    const actionButton = editable ? '<button type="submit" name="index" value="0">Go</button>' : '';
    const form = `<form id="changelist-form" method="post"><input name="csrfmiddlewaretoken" value="synthetic">${management}<select name="action"><option value="publish">Publish</option><option value="archive">Archive</option></select>${actionButton}${table ? `<div class="results" ${resultId ? `id="${resultId}"` : ''} style="direction:${rtl ? 'rtl' : 'ltr'}"><table><tbody><tr><td><input type="checkbox" name="_selected_action" value="3" checked></td><td>${fields}</td></tr></tbody></table></div>` : ''}<button type="submit" name="_save" value="Save">Save</button></form>`;
    const printTool = print ? '<div class="nova-changelist-controls" data-nova-print-tool hidden><button type="button" data-nova-print hidden>Print current page</button></div>' : '';
    const searchMarkup = (toolbar ? `<div id="toolbar">${search}</div>` : search) + printTool;
    const dateQuery = '?q=kept%20%26%20search&amp;o=-1.2&amp;_facets=True&amp;tag=one&amp;tag=two&amp;category=2&amp;status=active';
    const dateChoices = dateHierarchy === 'empty' ? '' : dateHierarchy === 'current' ? '<span>2026 年 12 月</span>' : [
        `<a href="${dateQuery}">全部日期</a>`,
        `<a href="${dateQuery}&amp;starts_on__year=2026">2026 年</a>`,
        `<a href="${dateQuery}&amp;starts_on__year=2026&amp;starts_on__month=12">12 月</a>`,
    ].map(link => dateHierarchy === 'legacy' ? `<li>${link}</li>` : link).join('\n');
    const dateLinks = dateHierarchy === 'legacy' ? `<div class="xfull"><ul class="toplinks">${dateChoices}</ul></div>`
        : `<nav class="toplinks"${structure === 'internal' ? ' aria-labelledby="date-hierarchy-label"' : ''}>
            ${structure === 'internal' ? '<span id="date-hierarchy-label">Filter by 专题开始日期</span>' : ''}
            ${dateChoices}
        </nav>`;
    const dateMarkup = dateHierarchy ? `<section class="nova-date-hierarchy" data-nova-date-hierarchy data-nova-date-field="${dateField}" data-nova-date-summary="${dateSummary}" aria-labelledby="nova-date-hierarchy-heading">
        <h3 id="nova-date-hierarchy-heading" hidden>专题开始日期</h3>
        <!-- Native date navigation; whitespace and comments are permitted. -->
        ${dateLinks}
    </section>` : '';
    const inner = structure === 'internal'
        ? `<div class="changelist-form-container">${filterHtml}<div>${searchMarkup}${dateMarkup}${dateExtension}${form}</div></div>`
        : `<div class="changelist-form-container">${searchMarkup}${dateMarkup}${dateExtension}${form}</div>${filterHtml}`;
    const dom = new JSDOM(`<body class="${body}"><script data-nova-search-placeholder="Search records…" data-nova-filters="筛选" data-nova-show-filters="显示过滤器" data-nova-hide-filters="隐藏过滤器" data-nova-scroll-table="横向滚动表格" data-nova-scroll-left="向左滚动表格" data-nova-scroll-right="向右滚动表格"></script><div id="changelist" class="module${filter ? ' filtered' : ''}">${active ? '<span data-nova-workbench-active hidden>已应用</span>' : ''}${inner}</div></body>`, {runScripts:'outside-only', url:`https://admin.example.test${pathname}?q=kept`});
    const {window: w} = dom;
    const d = w.document;
    w.matchMedia = media => ({media, matches: desktop, addEventListener() {}, removeEventListener() {}});
    const sizes = {viewport, width, collapsedViewport: viewport};
    const viewportSize = () => d.querySelector('#changelist').classList.contains('nova-filters-collapsed') ? sizes.collapsedViewport : sizes.viewport;
    Object.defineProperty(w.HTMLElement.prototype, 'clientWidth', {configurable:true, get() {
        if (this.classList.contains('results')) return viewportSize();
        return 0;
    }});
    Object.defineProperty(w.HTMLElement.prototype, 'scrollWidth', {configurable:true, get() {
        if (this.classList.contains('results') || this.tagName === 'TABLE') return Math.max(sizes.width, viewportSize());
        return this.clientWidth;
    }});
    const results = d.querySelector('.results');
    if (results) {
        let offset = 0;
        const clamp = value => rtl ? Math.max(-Math.max(0, sizes.width - viewportSize()), Math.min(0, value)) : Math.max(0, Math.min(Math.max(0, sizes.width - viewportSize()), value));
        Object.defineProperty(results, 'scrollLeft', {configurable:true, get() {return clamp(offset);}, set(value) {offset = clamp(value);}});
    }
    const observations = [];
    if (resizeObserver) w.ResizeObserver = class {
        constructor(callback) {this.callback = callback; observations.push(this); this.elements = [];}
        observe(element) {this.elements.push(element);}
    };
    else w.ResizeObserver = undefined;
    const storageKey = `nova.changelist.filters:${w.location.pathname}`;
    if (saved !== null) w.sessionStorage.setItem(storageKey, saved);
    if (storageFails) Object.defineProperty(w, 'sessionStorage', {get() {throw Error('Storage denied');}});
    else if (writeFails) w.Storage.prototype.setItem = () => {throw Error('Quota exceeded');};
    const before = d.body.innerHTML;
    if (evaluate) w.eval(script);
    return {w, d, sizes, results, observations, storageKey, before, close: () => w.close()};
}
function checkList(label, options, check) {
    const fixture = changelist(options);
    try {check(fixture); count++; console.log('PASS', label);} finally {fixture.close();}
}
const query = (fixture, selector) => fixture.d.querySelector(selector);
const contents = (w, form) => Array.from(new w.FormData(form));

for (const structure of ['external', 'internal']) {
    checkList(`${structure}: filter toggle is an independent localized button`, {structure}, f => {
        const toggle = query(f, '.nova-filter-toggle');
        assert.equal(toggle.type, 'button');
        assert.equal(toggle.closest('form'), null);
        assert.equal(toggle.parentElement.parentElement.id, 'toolbar');
        assert.equal(toggle.parentElement.previousElementSibling.id, 'changelist-search');
        assert.equal(toggle.getAttribute('aria-controls'), 'changelist-filter');
        assert.equal(toggle.getAttribute('aria-expanded'), 'true');
        assert.equal(toggle.textContent, '隐藏过滤器');
        toggle.focus();
        toggle.click();
        assert.equal(query(f, '#changelist-filter').hidden, true);
        assert.equal(query(f, '#changelist').classList.contains('nova-filters-collapsed'), true);
        assert.equal(toggle.getAttribute('aria-expanded'), 'false');
        assert.equal(toggle.textContent, '显示过滤器');
        toggle.click();
        assert.equal(query(f, '#changelist-filter').hidden, false);
        assert.equal(toggle.getAttribute('aria-expanded'), 'true');
        assert.equal(f.d.activeElement, toggle);
    });
    checkList(`${structure}: collapsing does not move controls or change GET/POST payloads`, {structure, evaluate:false}, f => {
        const controls = Array.from(f.d.querySelectorAll('form input, form select'));
        const parents = controls.map(control => control.parentNode);
        const forms = Array.from(f.d.querySelectorAll('form'));
        const payloads = forms.map(form => contents(f.w, form));
        const link = query(f, '#changelist-filter a');
        const destination = link.href;
        f.w.eval(script);
        query(f, '.nova-filter-toggle').click();
        query(f, '.nova-filter-toggle').click();
        assert.deepEqual(controls.map(control => control.parentNode), parents);
        assert.deepEqual(forms.map(form => contents(f.w, form)), payloads);
        assert.equal(query(f, '#changelist-search').method, 'get');
        assert.equal(query(f, '#changelist-form').method, 'post');
        assert.equal(link.href, destination);
        assert.equal(f.w.location.search, '?q=kept');
    });
}

// Django 5.2/6.0 and 6.1 place the native filter in different containers.
// Both layouts must keep that node and every existing form owner intact.
for (const structure of ['external', 'internal']) {
    for (const workbench of [false, true]) {
        for (const filterGroups of [1, 2]) {
            const body = `nova-admin${workbench ? ' nova-list-workbench' : ''}`;
            const options = {structure, body, filterGroups, active: workbench, editable: true, evaluate: false};
            const label = `${structure}, ${workbench ? 'workbench' : 'default'}, ${filterGroups} filter groups`;
            checkList(`${label}: desktop enhancement preserves sidebar DOM, native links and unsaved forms`, options, f => {
                const filter = query(f, '#changelist-filter');
                const position = [filter.parentNode, filter.previousElementSibling, filter.nextElementSibling];
                const details = [...filter.querySelectorAll('details')];
                const detailState = details.map(group => group.open);
                const links = [...filter.querySelectorAll('a')];
                const linkMarkup = links.map(link => link.outerHTML);
                const forms = [...f.d.forms];
                const formParents = forms.map(form => form.parentNode);
                const controls = [...f.d.querySelectorAll('form input, form select, form button')];
                const owners = controls.map(control => control.form);
                const parents = controls.map(control => control.parentNode);
                query(f, '#searchbar').value = 'unsaved search';
                query(f, '[name="form-0-stock"]').value = '31';
                query(f, '[name="form-0-featured"]').checked = false;
                query(f, '[name="action"]').value = 'archive';
                const payloads = forms.map(form => contents(f.w, form));
                f.w.eval(script);
                const toggle = query(f, '.nova-filter-toggle');
                assert.equal(filter.hidden, false, 'native sidebar starts expanded without a saved preference');
                assert.equal(query(f, '.nova-filter-band'), null);
                assert.equal(query(f, '.nova-quick-filter'), null, 'single groups stay in the original sidebar too');
                assert.equal(filter.closest('#toolbar'), null);
                assert.equal(toggle.closest('form'), null);
                assert.equal(toggle.parentElement.parentElement, query(f, '#toolbar'));
                assert.equal(toggle.classList.contains('nova-filter-toggle--active'), workbench);
                assert.equal(toggle.textContent, `隐藏过滤器${workbench ? ' · 已应用' : ''}`);
                toggle.click();
                assert.equal(filter.hidden, true);
                assert.equal(toggle.getAttribute('aria-expanded'), 'false');
                assert.equal(f.w.sessionStorage.getItem(f.storageKey), '1');
                assert.equal(toggle.textContent, `显示过滤器${workbench ? ' · 已应用' : ''}`);
                toggle.click();
                assert.equal(f.w.sessionStorage.getItem(f.storageKey), '0');
                assert.deepEqual([filter.parentNode, filter.previousElementSibling, filter.nextElementSibling], position);
                assert.deepEqual([...f.d.forms], forms);
                assert.deepEqual(forms.map(form => form.parentNode), formParents);
                assert.equal(f.d.querySelector('form form'), null);
                assert.deepEqual(controls.map(control => control.form), owners);
                assert.deepEqual(controls.map(control => control.parentNode), parents);
                assert.deepEqual(forms.map(form => contents(f.w, form)), payloads);
                assert.deepEqual(details.map(group => group.open), detailState);
                assert.deepEqual([...filter.querySelectorAll('a')], links);
                assert.deepEqual(links.map(link => link.outerHTML), linkMarkup);
                assert.equal(query(f, '[data-test-clear]').getAttribute('href'), '?q=kept&o=-1');
                assert.equal(query(f, '#changelist-filter .viewlink').getAttribute('href'), '?q=kept&category=2&status=active&o=-1&_facets=True');
                assert.equal(query(f, '#changelist-filter .hidelink').getAttribute('href'), '?q=kept&category=2&status=active&o=-1');
                const clickedLinks = [];
                const observeNavigation = event => {
                    if (!links.includes(event.target)) return;
                    clickedLinks.push({href: event.target.href, intercepted: event.defaultPrevented});
                    event.preventDefault(); // Observe the native destination without navigating jsdom.
                };
                f.d.addEventListener('click', observeNavigation);
                for (const link of links) link.click();
                f.d.removeEventListener('click', observeNavigation);
                assert.deepEqual(clickedLinks, links.map(link => ({href: link.href, intercepted: false})));

                const business = query(f, '#changelist-form');
                const submissions = [];
                business.addEventListener('submit', event => {
                    event.preventDefault();
                    submissions.push({submitter: event.submitter.name, data: [...new f.w.FormData(business, event.submitter)]});
                });
                query(f, 'button[name="index"]').click();
                query(f, 'button[name="_save"]').click();
                assert.deepEqual(submissions.map(item => item.submitter), ['index', '_save']);
                for (const [index, submission] of submissions.entries()) {
                    const payload = new Map(submission.data);
                    assert.equal(payload.get('csrfmiddlewaretoken'), 'synthetic');
                    assert.equal(payload.get('action'), 'archive');
                    assert.equal(payload.get('_selected_action'), '3');
                    assert.equal(payload.get('form-TOTAL_FORMS'), '1');
                    assert.equal(payload.get('form-INITIAL_FORMS'), '1');
                    assert.equal(payload.get('form-0-id'), '3');
                    assert.equal(payload.get('form-0-stock'), '31');
                    assert.equal(payload.has('form-0-featured'), false);
                    assert.equal(payload.has('q'), false);
                    assert.equal(payload.has('status'), false);
                    assert.equal(payload.get(index ? '_save' : 'index'), index ? 'Save' : '0');
                    assert.equal(payload.has(index ? 'index' : '_save'), false);
                }
                assert.deepEqual(contents(f.w, query(f, '#changelist-search')), [['q', 'unsaved search'], ['category', '2']]);
                assert.equal(f.w.location.search, '?q=kept');
            });
            checkList(`${label}: saved collapse and Escape keep focus and model-scoped preference`, {...options, evaluate: true, saved: '1'}, f => {
                const filter = query(f, '#changelist-filter');
                const toggle = query(f, '.nova-filter-toggle');
                const otherKey = 'nova.changelist.filters:/admin/catalog/tag/';
                f.w.sessionStorage.setItem(otherKey, '0');
                assert.equal(filter.hidden, true);
                assert.equal(toggle.getAttribute('aria-expanded'), 'false');
                toggle.click();
                query(f, '#filter-choice input').focus();
                const event = new f.w.KeyboardEvent('keydown', {key: 'Escape', cancelable: true, bubbles: true});
                f.d.activeElement.dispatchEvent(event);
                assert.equal(event.defaultPrevented, true);
                assert.equal(filter.hidden, true);
                assert.equal(f.d.activeElement, toggle);
                assert.equal(f.w.sessionStorage.getItem(f.storageKey), '1');
                assert.equal(f.w.sessionStorage.getItem(otherKey), '0');
                toggle.click();
                const outside = new f.w.KeyboardEvent('keydown', {key: 'Escape', cancelable: true, bubbles: true});
                query(f, '#searchbar').dispatchEvent(outside);
                assert.equal(outside.defaultPrevented, false);
                assert.equal(filter.hidden, false);
                f.w.eval(script);
                assert.equal(f.d.querySelectorAll('.nova-filter-toggle').length, 1);
                assert.equal(f.d.querySelectorAll('#changelist-filter').length, 1);
            });
        }
    }
    for (const filterGroups of [1, 2]) {
        checkList(`${structure}, ${filterGroups} filter groups: workbench creates only the missing toolbar`, {
            structure, filterGroups, body: 'nova-admin nova-list-workbench', toolbar: false, evaluate: false,
        }, f => {
            const filter = query(f, '#changelist-filter');
            const position = [filter.parentNode, filter.previousElementSibling, filter.nextElementSibling];
            const forms = [...f.d.forms];
            const payloads = forms.map(form => contents(f.w, form));
            f.w.eval(script);
            const toolbar = query(f, '#toolbar');
            const toggle = query(f, '.nova-filter-toggle');
            assert.equal(toolbar.nextElementSibling, query(f, '#changelist-form'));
            assert.equal(toolbar.querySelector('.nova-changelist-controls'), toggle.parentElement);
            assert.equal(toggle.closest('form'), null);
            assert.equal(toggle.classList.contains('nova-filter-toggle--active'), false);
            assert.equal(toggle.textContent, '隐藏过滤器');
            assert.equal(filter.hidden, false);
            assert.deepEqual([filter.parentNode, filter.previousElementSibling, filter.nextElementSibling], position);
            assert.deepEqual([...f.d.forms], forms);
            assert.deepEqual(forms.map(form => contents(f.w, form)), payloads);
            assert.equal(query(f, '.nova-filter-band, .nova-quick-filter'), null);
            assert.equal(f.d.querySelector('form form'), null);
        });
        for (const fallback of ['native', 'nojs']) {
            checkList(`${structure}, ${filterGroups} filter groups: ${fallback} keeps original sidebar and forms`, {
                structure, filterGroups, active: true, editable: true, saved: '1',
                body: fallback === 'native' ? 'nova-list-workbench' : 'nova-admin nova-list-workbench',
                evaluate: fallback !== 'nojs',
            }, f => {
                assert.equal(f.d.body.innerHTML, f.before);
                assert.equal(query(f, '#changelist-filter').hidden, false);
                assert.equal(query(f, '.nova-filter-toggle, .nova-filter-band, .nova-quick-filter'), null);
                assert.equal(query(f, '[name="form-0-stock"]').form, query(f, '#changelist-form'));
                assert.equal(f.d.querySelector('form form'), null);
            });
        }
    }
}
// The date_hierarchy block may be extended with independent business forms.
// Only the explicit, control-free native navigation may join the filter.
const dateExport = `<form id="date-export" method="post" action="/admin/catalog/product/export/">
    <input type="hidden" name="csrfmiddlewaretoken" value="export-synthetic">
    <textarea name="export_note">Initial note</textarea>
    <button type="submit" name="_export_csv" value="1">Export CSV</button>
</form><input name="export_extra" form="date-export" value="external owner">`;
for (const structure of ['external', 'internal']) {
    for (const filter of [false, true]) {
        for (const workbench of [false, true]) {
            checkList(`${structure}, ${filter ? 'existing' : 'date-only'} sidebar, ${workbench ? 'workbench' : 'default'}: native date links move without changing GET or independent POST contracts`, {
                structure, filter, body: `nova-admin${workbench ? ' nova-list-workbench' : ''}`,
                dateHierarchy: true, dateExtension: dateExport, editable: true, evaluate: false,
            }, f => {
                const dates = query(f, '[data-nova-date-hierarchy]');
                const dateParent = dates.parentNode;
                const remainingSiblings = [...dateParent.childNodes].filter(node => node !== dates);
                const originalFilter = query(f, '#changelist-filter');
                const filterPosition = originalFilter && [originalFilter.parentNode, originalFilter.previousElementSibling, originalFilter.nextElementSibling];
                const filterChildren = originalFilter && [...originalFilter.childNodes];
                const navigation = dates.querySelector('.toplinks');
                const links = [...navigation.querySelectorAll('a')];
                const linkMarkup = links.map(link => link.outerHTML);
                const clickedBeforeEnhancement = [];
                for (const link of links) link.addEventListener('click', () => clickedBeforeEnhancement.push(link));
                const forms = [...f.d.forms];
                const formParents = forms.map(form => form.parentNode);
                const controls = [...f.d.querySelectorAll('input, select, textarea, button')];
                const owners = controls.map(control => control.form);
                const parents = controls.map(control => control.parentNode);
                query(f, '#searchbar').value = 'unsaved & search';
                query(f, '[name="form-0-stock"]').value = '31';
                query(f, '[name="form-0-featured"]').checked = false;
                query(f, '[name="action"]').value = 'archive';
                query(f, '[name="export_note"]').value = 'unsaved export & note';
                const payloads = forms.map(form => contents(f.w, form));
                f.w.eval(script);
                const sidebar = query(f, '#changelist-filter');
                const group = query(f, 'details[data-nova-date-hierarchy]');
                assert.equal(group.parentNode, sidebar);
                assert.equal(sidebar.lastElementChild, group);
                assert.equal(group.open, true);
                assert.deepEqual([...group.children].map(node => node.tagName), ['SUMMARY', 'UL']);
                assert.equal(group.firstElementChild.textContent, '以 专题开始日期');
                assert.equal(group.dataset.filterTitle, 'nova.date_hierarchy:/admin/catalog/product/:starts_on');
                const choices = [...group.lastElementChild.children];
                assert.deepEqual(choices.map(node => node.tagName), ['LI', 'LI', 'LI']);
                assert.deepEqual(choices.map(node => node.firstElementChild), links);
                assert.ok(choices.every(node => node.childNodes.length === 1));
                assert.equal(dates.isConnected, false);
                assert.equal(navigation.isConnected, false);
                assert.equal(query(f, '.toplinks, #date-hierarchy-label, #nova-date-hierarchy-heading'), null);
                assert.deepEqual([...dateParent.childNodes], remainingSiblings);
                if (originalFilter) {
                    assert.equal(sidebar, originalFilter);
                    assert.deepEqual([sidebar.parentNode, sidebar.previousElementSibling, sidebar.nextElementSibling], filterPosition);
                    assert.deepEqual([...sidebar.childNodes], [...filterChildren, group]);
                } else {
                    assert.equal(sidebar.tagName, 'ASIDE');
                    assert.equal(sidebar.parentNode, query(f, '#changelist'));
                    assert.equal(query(f, '#changelist').lastElementChild, sidebar);
                    assert.equal(f.d.getElementById(sidebar.getAttribute('aria-labelledby')).textContent, '筛选');
                    assert.equal(query(f, '#changelist').classList.contains('filtered'), true);
                }
                assert.deepEqual([...group.querySelectorAll('a')], links);
                assert.deepEqual(links.map(link => link.outerHTML), linkMarkup);
                for (const [index, link] of links.entries()) {
                    const params = new URL(link.href).searchParams;
                    assert.equal(params.get('q'), 'kept & search');
                    assert.equal(params.get('o'), '-1.2');
                    assert.equal(params.get('_facets'), 'True');
                    assert.deepEqual(params.getAll('tag'), ['one', 'two']);
                    assert.equal(params.get('category'), '2');
                    assert.equal(params.get('status'), 'active');
                    assert.equal(params.get('starts_on__year'), index ? '2026' : null);
                    assert.equal(params.get('starts_on__month'), index === 2 ? '12' : null);
                }
                const clicked = [];
                const observeNavigation = event => {
                    if (!links.includes(event.target)) return;
                    clicked.push({node: event.target, href: event.target.href, intercepted: event.defaultPrevented});
                    event.preventDefault(); // Keep jsdom local after observing the native click.
                };
                f.w.addEventListener('click', observeNavigation);
                links.forEach(link => link.click());
                f.w.removeEventListener('click', observeNavigation);
                assert.deepEqual(clicked, links.map(link => ({node: link, href: link.href, intercepted: false})));
                assert.deepEqual(clickedBeforeEnhancement, links);
                assert.deepEqual([...f.d.forms], forms);
                assert.deepEqual(forms.map(form => form.parentNode), formParents);
                assert.deepEqual(forms.map(form => contents(f.w, form)), payloads);
                assert.deepEqual(controls.map(control => control.form), owners);
                assert.deepEqual(controls.map(control => control.parentNode), parents);
                assert.equal(query(f, '#date-export').closest('#changelist-filter'), null);
                assert.equal(query(f, '[name="export_extra"]').form, query(f, '#date-export'));
                assert.equal(query(f, 'form form'), null);
                for (const [formId, buttonName] of [['date-export', '_export_csv'], ['changelist-form', '_save']]) {
                    const form = f.d.getElementById(formId);
                    const submissions = [];
                    form.addEventListener('submit', event => {
                        event.preventDefault();
                        submissions.push(new Map(new f.w.FormData(form, event.submitter)));
                    });
                    query(f, `button[name="${buttonName}"]`).click();
                    assert.equal(submissions.length, 1);
                    const [payload] = submissions;
                    if (formId === 'date-export') {
                        assert.equal(form.method, 'post');
                        assert.equal(form.getAttribute('action'), '/admin/catalog/product/export/');
                        assert.deepEqual([...payload], [['csrfmiddlewaretoken', 'export-synthetic'], ['export_note', 'unsaved export & note'], ['_export_csv', '1'], ['export_extra', 'external owner']]);
                    } else {
                        assert.equal(payload.get('_save'), 'Save');
                        assert.equal(payload.get('form-0-stock'), '31');
                        assert.equal(payload.get('form-TOTAL_FORMS'), '1');
                        assert.equal(payload.get('action'), 'archive');
                        assert.equal(payload.get('csrfmiddlewaretoken'), 'synthetic');
                        assert.equal(payload.has('form-0-featured'), false);
                        assert.equal(payload.has('export_note'), false);
                    }
                    assert.equal(payload.has('q'), false);
                }
                assert.deepEqual(contents(f.w, query(f, '#changelist-search')), [['q', 'unsaved & search'], ['category', '2']]);
                assert.equal(f.w.location.search, '?q=kept');
                f.w.eval(script);
                assert.equal(f.d.querySelectorAll('#changelist-filter').length, 1);
                assert.equal(f.d.querySelectorAll('[data-nova-date-hierarchy]').length, 1);
                assert.equal(f.d.querySelectorAll('.nova-filter-toggle').length, 1);
                assert.equal(sidebar.lastElementChild, group);
            });
        }
        for (const dateHierarchy of ['empty', 'current']) {
            checkList(`${structure}, ${filter ? 'existing' : 'no'} filter: ${dateHierarchy} dates create no sidebar or date toggle`, {
                structure, filter, dateHierarchy, evaluate: false,
            }, f => {
                const dates = query(f, '[data-nova-date-hierarchy]');
                const position = [dates.parentNode, dates.previousElementSibling, dates.nextElementSibling];
                const markup = dates.innerHTML;
                const sidebar = query(f, '#changelist-filter');
                const children = sidebar && [...sidebar.childNodes];
                f.w.eval(script);
                assert.deepEqual([dates.parentNode, dates.previousElementSibling, dates.nextElementSibling], position);
                assert.equal(dates.innerHTML, markup);
                assert.equal(dates.hidden, dateHierarchy === 'empty');
                assert.equal(query(f, '#changelist-filter'), sidebar);
                if (sidebar) assert.deepEqual([...sidebar.childNodes], children);
                assert.equal(f.d.querySelectorAll('.nova-filter-toggle').length, filter ? 1 : 0);
                assert.equal(query(f, '#changelist').classList.contains('filtered'), filter);
            });
        }
        for (const fallback of ['native', 'nojs']) {
            checkList(`${structure}, ${filter ? 'existing' : 'no'} filter: ${fallback} leaves date navigation and export form untouched`, {
                structure, filter, dateHierarchy: true, dateExtension: dateExport,
                body: fallback === 'native' ? 'nova-list-workbench' : 'nova-admin nova-list-workbench',
                evaluate: fallback !== 'nojs',
            }, f => {
                assert.equal(f.d.body.innerHTML, f.before);
                assert.equal(query(f, '[data-nova-date-hierarchy]').closest('#changelist-filter'), null);
                assert.equal(query(f, '.nova-filter-toggle'), null);
                assert.equal(query(f, '[name="export_note"]').form, query(f, '#date-export'));
                if (structure === 'internal') assert.equal(query(f, '#date-hierarchy-label').textContent, 'Filter by 专题开始日期');
            });
        }
    }
    checkList(`${structure}: date summary falls back to the field heading when no translated summary is supplied`, {
        structure, filter: false, dateHierarchy: true, evaluate: false,
    }, f => {
        const dates = query(f, '[data-nova-date-hierarchy]');
        delete dates.dataset.novaDateSummary;
        f.w.eval(script);
        const group = query(f, 'details[data-nova-date-hierarchy]');
        assert.equal(group.firstElementChild.tagName, 'SUMMARY');
        assert.equal(group.firstElementChild.textContent, '专题开始日期');
        assert.equal(group.open, true);
    });
    checkList(`${structure}: selected day remains the original non-interactive text node`, {
        structure, filter: false, dateHierarchy: true, evaluate: false,
    }, f => {
        const navigation = query(f, '.toplinks');
        const currentText = f.d.createTextNode(' 2026 年 12 月 3 日 ');
        navigation.lastElementChild.replaceWith(currentText);
        const links = [...navigation.querySelectorAll('a')];
        const hrefs = links.map(link => link.getAttribute('href'));
        f.w.eval(script);
        const group = query(f, 'details[data-nova-date-hierarchy]');
        const current = group.querySelector('ul > li.selected > span[aria-current="date"]');
        assert.equal(current.tagName, 'SPAN');
        assert.equal(current.getAttribute('aria-current'), 'date');
        assert.equal(current.firstChild, currentText);
        assert.equal(current.textContent, ' 2026 年 12 月 3 日 ');
        assert.equal(current.hasAttribute('href'), false);
        assert.equal(current.hasAttribute('tabindex'), false);
        assert.equal(current.closest('a, button'), null);
        assert.equal(current.querySelector('a, button'), null);
        assert.deepEqual([...group.querySelectorAll('a')], links);
        assert.deepEqual(links.map(link => link.getAttribute('href')), hrefs);
        assert.equal(group.parentNode, query(f, '#changelist-filter'));
        assert.equal(navigation.isConnected, false);
        assert.equal(query(f, '.nova-date-current'), null);
        f.w.eval(script);
        assert.equal(group.querySelectorAll('[aria-current="date"]').length, 1);
        assert.equal(current.firstChild, currentText);
    });
    checkList(`${structure}: date-only sidebar restores saved collapse, Escape focus and model-scoped preference`, {
        structure, filter: false, dateHierarchy: true, saved: '1',
    }, f => {
        const sidebar = query(f, '#changelist-filter');
        const toggle = query(f, '.nova-filter-toggle');
        const link = query(f, '[data-nova-date-hierarchy] a');
        const otherKey = 'nova.changelist.filters:/admin/catalog/tag/';
        f.w.sessionStorage.setItem(otherKey, '0');
        assert.equal(sidebar.hidden, true);
        assert.equal(toggle.getAttribute('aria-expanded'), 'false');
        assert.equal(toggle.closest('form'), null);
        toggle.click();
        link.focus();
        const escape = new f.w.KeyboardEvent('keydown', {key: 'Escape', bubbles: true, cancelable: true});
        link.dispatchEvent(escape);
        assert.equal(escape.defaultPrevented, true);
        assert.equal(sidebar.hidden, true);
        assert.equal(f.d.activeElement, toggle);
        assert.equal(f.w.sessionStorage.getItem(f.storageKey), '1');
        assert.equal(f.w.sessionStorage.getItem(otherKey), '0');
        toggle.click();
        assert.equal(sidebar.hidden, false);
        assert.equal(f.w.sessionStorage.getItem(f.storageKey), '0');
        link.focus();
        toggle.click();
        assert.equal(f.d.activeElement, toggle);
        f.w.eval(script);
        assert.equal(query(f, '#changelist-filter'), sidebar);
        assert.equal(f.d.querySelectorAll('.nova-filter-toggle').length, 1);
    });
}
for (const filter of [false, true]) {
    checkList(`Legacy xfull date list with ${filter ? 'existing' : 'no'} filter becomes native choices with the same links`, {
        filter, dateHierarchy: 'legacy', evaluate: false,
    }, f => {
        const dates = query(f, '[data-nova-date-hierarchy]');
        const box = dates.querySelector('.xfull');
        const links = [...dates.querySelectorAll('a')];
        const markup = links.map(link => link.outerHTML);
        f.w.eval(script);
        const group = query(f, 'details[data-nova-date-hierarchy]');
        assert.equal(group.parentNode, query(f, '#changelist-filter'));
        assert.equal(dates.isConnected, false);
        assert.equal(box.isConnected, false);
        assert.deepEqual([...group.querySelectorAll(':scope > ul > li > a')], links);
        assert.deepEqual(links.map(link => link.outerHTML), markup);
    });
}
const dateHostCases = [
    ['extra message beside date links', true, dates => dates.insertAdjacentHTML('beforeend', '<p>Export requires approval.</p>')],
    ['extra message inside native navigation', true, dates => dates.querySelector('.toplinks').insertAdjacentHTML('beforeend', '<p>Host calendar instructions remain here.</p>')],
    ['extra message without date links', 'empty', dates => dates.insertAdjacentHTML('beforeend', '<p>No matching dates; export is still available.</p>')],
    ['custom navigation without links', 'empty', dates => dates.querySelector('.toplinks').insertAdjacentHTML('beforeend', '<strong>No dates in this workspace.</strong>')],
    ['custom wrapper without native navigation', true, dates => {dates.querySelector('.toplinks').remove(); dates.insertAdjacentHTML('beforeend', '<p>Host calendar unavailable.</p>');}],
    ['business form inside wrapper', true, dates => dates.insertAdjacentHTML('beforeend', '<form id="host-date-form" method="post"><input name="host_note" value="unsaved host note"><button name="export" value="1">Export</button></form>')],
    ['control inside native navigation', true, dates => dates.querySelector('.toplinks').insertAdjacentHTML('beforeend', '<input name="host_date" value="2026" form="changelist-form">')],
    ['wrapper owned by a business form', true, dates => {const form = dates.ownerDocument.createElement('form'); form.id = 'host-date-form'; form.method = 'post'; dates.before(form); form.append(dates); form.insertAdjacentHTML('beforeend', '<input name="host_note" value="unsaved host note">');}],
];
for (const structure of ['external', 'internal']) {
    for (const [name, dateHierarchy, customize] of dateHostCases) {
        checkList(`${structure}: ${name} is neither moved nor hidden`, {
            structure, filter: false, dateHierarchy, evaluate: false,
        }, f => {
            const dates = query(f, '[data-nova-date-hierarchy]');
            customize(dates);
            const position = [dates.parentNode, dates.previousElementSibling, dates.nextElementSibling];
            const markup = dates.outerHTML;
            const forms = [...f.d.forms];
            const payloads = forms.map(form => contents(f.w, form));
            const controls = [...f.d.querySelectorAll('input, select, textarea, button')];
            const owners = controls.map(control => control.form);
            f.w.eval(script);
            assert.deepEqual([dates.parentNode, dates.previousElementSibling, dates.nextElementSibling], position);
            assert.equal(dates.outerHTML, markup);
            assert.equal(dates.hidden, false);
            assert.equal(query(f, '#changelist-filter, .nova-filter-toggle'), null);
            assert.deepEqual([...f.d.forms], forms);
            assert.deepEqual(forms.map(form => contents(f.w, form)), payloads);
            assert.deepEqual(controls.map(control => control.form), owners);
        });
    }
}

checkList('No JavaScript leaves the original filter visible', {evaluate:false}, f => {
    assert.equal(query(f, '#changelist-filter').hidden, false);
    assert.equal(query(f, '.nova-filter-toggle'), null);
    assert.equal(query(f, '.nova-results-scroll-tools'), null);
});
checkList('Native mode receives no list enhancement or DOM mutation', {body:''}, f => {
    assert.equal(f.d.body.innerHTML, f.before);
});
checkList('Pages without filters still receive horizontal scrolling', {filter:false}, f => {
    assert.equal(query(f, '.nova-filter-toggle'), null);
    assert.equal(query(f, '.nova-results-scroll-tools').hidden, false);
});
checkList('Pages without search toolbar or results keep a standalone filter control', {table:false, toolbar:false}, f => {
    assert.equal(query(f, '.nova-changelist-controls').nextElementSibling, query(f, '#changelist'));
    assert.equal(query(f, '.nova-results-scroll-tools'), null);
    query(f, '.nova-filter-toggle').click();
    assert.equal(query(f, '#changelist-filter').hidden, true);
});
checkList('Print shares the search toolbar group with the filter toggle', {print:true}, f => {
    const controls = query(f, '#toolbar > [data-nova-print-tool]');
    assert.equal(controls.hidden, false);
    assert.equal(controls.firstElementChild, query(f, '.nova-filter-toggle'));
    assert.equal(controls.lastElementChild, query(f, '[data-nova-print]'));
    assert.equal(controls.lastElementChild.hidden, true);
    assert.equal(controls.closest('form'), null);
});
for (const toolbar of [true, false]) {
    checkList(`Print-only group keeps a position ${toolbar ? 'in the search toolbar' : 'above the list'}`, {print:true, filter:false, toolbar}, f => {
        const controls = query(f, '[data-nova-print-tool]');
        assert.equal(controls.hidden, true);
        assert.equal(query(f, '.nova-filter-toggle'), null);
        if (toolbar) assert.equal(controls.parentElement, query(f, '#toolbar'));
        else assert.equal(controls.nextElementSibling, query(f, '#changelist'));
    });
}
checkList('Collapsing while focus is in the filter returns focus to its toggle', {}, f => {
    query(f, '#filter-choice input').focus();
    query(f, '.nova-filter-toggle').click();
    assert.equal(f.d.activeElement, query(f, '.nova-filter-toggle'));
    query(f, '.nova-filter-toggle').click();
    assert.equal(f.d.activeElement, query(f, '.nova-filter-toggle'));
});
checkList('Saved state is restored and reopening updates only this model path', {saved:'1'}, f => {
    const otherKey = 'nova.changelist.filters:/admin/catalog/tag/';
    f.w.sessionStorage.setItem(otherKey, '1');
    assert.equal(query(f, '#changelist-filter').hidden, true);
    assert.equal(query(f, '.nova-filter-toggle').getAttribute('aria-expanded'), 'false');
    query(f, '.nova-filter-toggle').click();
    assert.equal(f.w.sessionStorage.getItem(f.storageKey), '0');
    assert.equal(f.w.sessionStorage.getItem(otherKey), '1');
});
checkList('Invalid stored filter state leaves the default visible', {saved:'invalid'}, f => {
    assert.equal(query(f, '#changelist-filter').hidden, false);
});
for (const options of [{storageFails:true}, {writeFails:true}]) {
    checkList(`Storage ${options.storageFails ? 'access' : 'write'} failure does not break filter controls`, options, f => {
        query(f, '.nova-filter-toggle').click();
        assert.equal(query(f, '#changelist-filter').hidden, true);
        query(f, '.nova-filter-toggle').click();
        assert.equal(query(f, '#changelist-filter').hidden, false);
    });
}
checkList('Overflow toolbar has a named native range slider and independent arrow buttons', {resultId:'existing-results'}, f => {
    const tools = query(f, '.nova-results-scroll-tools');
    const bar = query(f, '.nova-results-scrollbar');
    assert.equal(tools.nextElementSibling, f.results);
    assert.equal(tools.hidden, false);
    assert.equal(bar.tabIndex, 0);
    assert.equal(bar.tagName, 'INPUT');
    assert.equal(bar.type, 'range');
    assert.equal(bar.hasAttribute('role'), false);
    assert.equal(bar.hasAttribute('name'), false);
    assert.equal(bar.min, '0');
    assert.equal(bar.step, '1');
    assert.equal(bar.valueAsNumber, 0);
    assert.equal(bar.getAttribute('aria-label'), '横向滚动表格');
    assert.equal(bar.getAttribute('aria-controls'), 'existing-results');
    assert.equal(query(f, '.nova-results-scroll-left').type, 'button');
    assert.equal(query(f, '.nova-results-scroll-right').type, 'button');
    assert.equal(query(f, '.nova-results-scroll-left').getAttribute('aria-label'), '向左滚动表格');
    assert.equal(query(f, '.nova-results-scroll-right').getAttribute('aria-label'), '向右滚动表格');
    assert.equal(Number(bar.max), f.results.scrollWidth - f.results.clientWidth);
    const payload = contents(f.w, query(f, '#changelist-form'));
    assert.deepEqual(payload.map(([name]) => name), ['csrfmiddlewaretoken', 'action', '_selected_action']);
});
checkList('Tables that initially fit keep the extra toolbar hidden', {width:240}, f => {
    assert.equal(query(f, '.nova-results-scroll-tools').hidden, true);
    assert.equal(f.results.scrollLeft, 0);
    assert.equal(f.results.hasAttribute('tabindex'), false);
});
checkList('Arrow clicks scroll to both ends without submitting the form', {}, f => {
    let submissions = 0;
    query(f, '#changelist-form').addEventListener('submit', event => {submissions++; event.preventDefault();});
    const left = query(f, '.nova-results-scroll-left');
    const right = query(f, '.nova-results-scroll-right');
    assert.equal(left.disabled, true);
    assert.equal(right.disabled, false);
    right.click();
    assert.equal(f.results.scrollLeft, 240);
    right.click(); right.click();
    assert.equal(f.results.scrollLeft, 680);
    assert.equal(right.disabled, true);
    left.click(); left.click(); left.click();
    assert.equal(f.results.scrollLeft, 0);
    assert.equal(left.disabled, true);
    assert.equal(submissions, 0);
});
checkList('Slider input and committed change synchronize the original results', {}, f => {
    const bar = query(f, '.nova-results-scrollbar');
    bar.value = '300';
    bar.dispatchEvent(new f.w.Event('input', {bubbles:true}));
    assert.equal(f.results.scrollLeft, 300);
    bar.value = bar.max;
    bar.dispatchEvent(new f.w.Event('change', {bubbles:true}));
    assert.equal(f.results.scrollLeft, 680);
    assert.equal(query(f, '.nova-results-scroll-right').disabled, true);
});
checkList('Touch or native scrolling in results synchronizes the slider position', {}, f => {
    f.results.scrollLeft = 420;
    f.results.dispatchEvent(new f.w.Event('scroll'));
    assert.equal(query(f, '.nova-results-scrollbar').valueAsNumber, 420);
});
checkList('Keyboard arrows and Home/End scroll while unrelated shortcuts stay native', {}, f => {
    const bar = query(f, '.nova-results-scrollbar');
    bar.focus();
    for (const [key, expected] of [['ArrowRight',40], ['End',680], ['ArrowLeft',640], ['Home',0]]) {
        const event = new f.w.KeyboardEvent('keydown', {key, cancelable:true, bubbles:true});
        bar.dispatchEvent(event);
        assert.equal(event.defaultPrevented, true);
        assert.equal(f.results.scrollLeft, expected);
        assert.equal(bar.valueAsNumber, expected);
    }
    for (const options of [{key:'Escape'}, {key:'ArrowRight', ctrlKey:true}]) {
        const event = new f.w.KeyboardEvent('keydown', {...options, cancelable:true});
        bar.dispatchEvent(event);
        assert.equal(event.defaultPrevented, false);
        assert.equal(f.results.scrollLeft, 0);
    }
});
checkList('ResizeObserver tracks viewport/table changes and handles focus when overflow disappears', {}, f => {
    const observer = f.observations[0];
    const bar = query(f, '.nova-results-scrollbar');
    assert.deepEqual(observer.elements, [f.results, f.results.querySelector('table')]);
    bar.focus();
    f.sizes.viewport = 1200;
    observer.callback();
    assert.equal(query(f, '.nova-results-scroll-tools').hidden, true);
    assert.equal(f.d.activeElement, f.results);
    f.sizes.width = 1800;
    observer.callback();
    assert.equal(query(f, '.nova-results-scroll-tools').hidden, false);
    assert.equal(Number(bar.max), 600);
    assert.equal(bar.disabled, false);
    bar.value = '600';
    bar.dispatchEvent(new f.w.Event('input'));
    assert.equal(f.results.scrollLeft, 600);
});
checkList('Window resize updates overflow when ResizeObserver is unavailable', {resizeObserver:false}, f => {
    f.sizes.width = 300;
    f.w.dispatchEvent(new f.w.Event('resize'));
    assert.equal(query(f, '.nova-results-scroll-tools').hidden, true);
    f.sizes.width = 1400;
    f.w.dispatchEvent(new f.w.Event('resize'));
    assert.equal(query(f, '.nova-results-scroll-tools').hidden, false);
});
checkList('Collapsing/reopening the filter recalculates a widened content viewport', {}, f => {
    f.sizes.width = 700;
    f.sizes.collapsedViewport = 900;
    query(f, '.nova-filter-toggle').click();
    assert.equal(query(f, '.nova-results-scroll-tools').hidden, true);
    query(f, '.nova-filter-toggle').click();
    assert.equal(query(f, '.nova-results-scroll-tools').hidden, false);
    const bar = query(f, '.nova-results-scrollbar');
    assert.equal(Number(bar.max), 380);
});
checkList('RTL physical arrows and keyboard endpoints synchronize negative offsets', {rtl:true}, f => {
    const left = query(f, '.nova-results-scroll-left');
    const right = query(f, '.nova-results-scroll-right');
    const bar = query(f, '.nova-results-scrollbar');
    assert.equal(bar.dir, 'rtl');
    assert.equal(right.disabled, true);
    left.click();
    assert.equal(f.results.scrollLeft, -240);
    assert.equal(bar.valueAsNumber, 240);
    bar.value = '360';
    bar.dispatchEvent(new f.w.Event('input'));
    assert.equal(f.results.scrollLeft, -360);
    bar.dispatchEvent(new f.w.KeyboardEvent('keydown', {key:'End', cancelable:true}));
    assert.equal(f.results.scrollLeft, -680);
    assert.equal(bar.valueAsNumber, 680);
    assert.equal(left.disabled, true);
    right.click();
    assert.equal(f.results.scrollLeft, -440);
    bar.dispatchEvent(new f.w.KeyboardEvent('keydown', {key:'Home', cancelable:true}));
    assert.equal(f.results.scrollLeft, 0);
});
checkList('Repeated script loading does not duplicate controls or click handlers', {}, f => {
    f.w.eval(script);
    assert.equal(f.d.querySelectorAll('.nova-filter-toggle').length, 1);
    assert.equal(f.d.querySelectorAll('.nova-results-scroll-tools').length, 1);
    query(f, '.nova-results-scroll-right').click();
    assert.equal(f.results.scrollLeft, 240);
});

// Actual Django header structure. Native URLs are intentionally different for
// primary, toggle and remove so a regression cannot conflate their contracts.
function sorting({body = 'nova-admin', priorities = true, name = '中文 Long name'} = {}, check) {
    const options = (direction, priority, field) => `<div class="sortoptions"><a class="sortremove" href="?q=kept&o=${field}" title="Remove from sorting"></a>${priorities ? `<span class="sortpriority" title="Sorting priority: ${priority}">${priority}</span>` : ''}<a class="toggle ${direction}" href="?q=kept&o=${field}.toggle" title="Toggle sorting"></a></div>`;
    const html = `<body class="${body}"><div id="changelist"><div class="results"><table id="result_list"><thead><tr>
      <th scope="col" class="sortable column-name"><div class="text"><a href="?q=kept&o=1.-4">${name}</a></div><div class="clear"></div></th>
      <th scope="col" class="column-image"><div class="text"><span>Image</span></div></th>
      <th scope="col" class="sortable sorted ascending column-price">${options('ascending', 1, 4)}<div class="text"><a href="?q=kept&o=-4.6">Price</a></div><div class="clear"></div></th>
      ${priorities ? `<th scope="col" class="sortable sorted descending column-state">${options('descending', 2, 6)}<div class="text"><a href="?q=kept&o=6.4">State</a></div><div class="clear"></div></th>` : ''}
    </tr></thead></table></div></div></body>`;
    const dom = new JSDOM(html, {runScripts:'outside-only', url:'https://admin.example.test/list/?q=kept'});
    const d = dom.window.document;
    const links = [...d.querySelectorAll('a')].map(a => a.outerHTML);
    try {dom.window.eval(script); check(d, links, dom.window); count++; console.log('PASS sorting', check.name);} finally {dom.window.close();}
}
sorting({}, function nativeHrefAndState(d, links) {
    assert.deepEqual([...d.querySelectorAll('a')].map(a => a.getAttribute('href')).sort(), links.map(html => new JSDOM(html).window.document.querySelector('a').getAttribute('href')).sort());
    assert.equal(d.querySelector('.column-price').getAttribute('aria-sort'), 'ascending');
    assert.equal(d.querySelector('.column-state').hasAttribute('aria-sort'), false);
    assert.equal(d.querySelectorAll('[aria-sort]').length, 1);
    assert.equal(d.querySelector('.column-image .nova-sort-heading'), null);
    assert.match(d.querySelector('.column-state .text a').getAttribute('aria-label'), /Descending; Sorting priority: 2. Sort ascending. Make primary sort/);
    assert.match(d.querySelector('.column-state .toggle').getAttribute('aria-label'), /Sort ascending$/);
    assert.doesNotMatch(d.querySelector('.column-state .toggle').getAttribute('aria-label'), /primary/);
    assert.match(d.querySelector('.sortremove').getAttribute('aria-label'), /Price.*Remove from sorting/);
});
sorting({priorities:false}, function singleSort(d) {
    assert.equal(d.querySelector('.column-price').getAttribute('aria-sort'), 'ascending');
    assert.match(d.querySelector('.column-name a').getAttribute('aria-label'), /Sort ascending. Make primary sort/);
});
sorting({body:''}, function nativeMode(d, links) {
    assert.deepEqual([...d.querySelectorAll('a')].map(a => a.outerHTML), links);
    assert.equal(d.querySelector('.nova-sort-heading'), null);
});
sorting({}, function repeatedEnhancement(d, links, window) {
    const html = d.querySelector('#result_list').outerHTML;
    window.eval(script);
    assert.equal(d.querySelector('#result_list').outerHTML, html);
});


sorting({}, function nonSortablePrimary(d, links, window) {
    // Re-run on a fresh native header where the host hid primary sorting.
    const primary = d.querySelector('.column-price');
    primary.remove();
    const cl = d.querySelector('#changelist');
    delete cl.dataset.novaEnhanced;
    const secondary = d.querySelector('.column-state');
    secondary.removeAttribute('aria-sort');
    window.eval(script);
    assert.equal(secondary.hasAttribute('aria-sort'), false);
});

sorting({name:'商品名称及所属业务分组的长列名 LongUnbrokenColumnHeadingForWrapping'}, function longLabel(d) {
    assert.ok(d.querySelector('.column-name .nova-sort-heading--long'));
    assert.equal(d.querySelector('.column-price .nova-sort-heading--long'), null);
});
count += await testColumns();
console.log(`TOTAL ${count} changelist enhancement tests passed`);
await import('./test-print.mjs');
await import('./test-messages.mjs');
await import('./test-markdown.mjs');
await import('./test-daily-chart.mjs');
await import('./test-category-chart.mjs');
await import('./test-tag-rules.mjs');
await import('./test-form-sections.mjs');
await import('./test-list-layout.mjs');
await import('./test-action-selection.mjs');
