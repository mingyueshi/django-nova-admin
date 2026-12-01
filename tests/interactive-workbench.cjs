const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { JSDOM } = require('jsdom');
const { createApp } = require('./dom-runtime.cjs');

async function run() {
  const root = path.join(__dirname, '../dist');
  const landing = await createApp();
  try {
    assert.equal(landing.d.querySelector('a[href="./interactive/"]').textContent, '新版交互演示');
  } finally {
    landing.close();
  }
  const html = fs.readFileSync(path.join(root, 'interactive/index.html'), 'utf8');
  assert.match(html, /connect-src 'none'; form-action 'none'/);
  const dom = new JSDOM(html, { url: 'https://example.test/interactive/', runScripts: 'outside-only' });
  try {
    const { window } = dom;
    const { document } = window;
    const select = (selector) => document.querySelector(selector);
    const click = (selector) => select(selector).click();
    const set = (selector, value) => { select(selector).value = value; };
    const wait = () => new Promise((resolve) => window.setTimeout(resolve, 10));
    window.scrollTo = () => {};
    window.HTMLElement.prototype.scrollIntoView = () => {};
    window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
    window.HTMLDialogElement.prototype.close = function () {
      this.open = false;
      this.dispatchEvent(new window.Event('close'));
    };
    window.fetch = () => { throw new Error('Interactive fixtures must not call fetch'); };
    const modules = new Map();
    const context = dom.getInternalVMContext();
    function load(file) {
      if (!modules.has(file)) modules.set(file, new vm.SourceTextModule(fs.readFileSync(file, 'utf8'), {context, identifier:file}));
      return modules.get(file);
    }
    const entry = load(path.join(root, 'js/interactive-workbench.js'));
    await entry.link((specifier, parent) => load(path.resolve(path.dirname(parent.identifier), specifier)));
    await entry.evaluate();
    assert.equal(select('#list').hidden, false);
    assert.equal(select('#nx-scenarios a[aria-current]').hash, '#list');
    click('[data-nx-side]');
    assert.equal(select('[data-nx-side]').getAttribute('aria-expanded'), 'false');
    click('[data-nx-sort]');
    assert.equal(select('[data-nx-price]').getAttribute('aria-sort'), 'ascending');
    assert.equal(select('[data-nx-row]').dataset.nxRow, 'FOLD-05');
    click('[data-nx-sort]');
    assert.equal(select('[data-nx-price]').getAttribute('aria-sort'), 'descending');
    assert.equal(select('[data-nx-row]').dataset.nxRow, 'HALO-03');
    set('[data-nx-filters] [name=status]', 'active');
    select('[data-nx-filters]').dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }));
    assert.equal(document.querySelectorAll('[data-nx-row]').length, 3);
    click('[data-nx-all]');
    click('[data-nx-bulk]');
    click('[data-nx-bulk-cancel]');
    assert.equal(document.querySelectorAll('[data-nx-row]').length, 3);
    click('[data-nx-bulk]');
    click('[data-nx-bulk-confirm]');
    assert.equal(document.querySelectorAll('[data-nx-row]').length, 0);
    click('[data-nx-undo]');
    assert.equal(document.querySelectorAll('[data-nx-row]').length, 3);
    click('[data-nx-list-reset]');
    assert.equal(document.querySelectorAll('[data-nx-row]').length, 6);
    click('[data-nx-quick]');
    set('[data-nx-command-input]', '日期');
    select('[data-nx-command-input]').dispatchEvent(new window.Event('input', { bubbles: true }));
    assert.equal(document.querySelectorAll('[data-nx-command-results] a').length, 1);
    click('[data-nx-command-results] a');
    await wait();
    assert.equal(select('#profile').hidden, false);
    set('[name=displayName]', '合成草稿');
    click('#nx-profile-tab-history');
    click('#nx-profile-date-trigger');
    click('[data-calendar-date="2026-11-27"]');
    click('[data-calendar-cancel]');
    assert.equal(select('[data-profile-date-value]').textContent, '2026-11-26');
    click('#nx-profile-date-trigger');
    click('[data-calendar-date="2026-11-27"]');
    click('[data-calendar-apply]');
    assert.equal(select('[data-profile-date-value]').textContent, '2026-11-27');
    click('#nx-profile-tab-details');
    assert.equal(select('[name=displayName]').value, '合成草稿');
    click('[data-profile-reset]');
    assert.equal(select('[name=displayName]').value, '周亦辰');
    click('#nx-scenarios a[href="#tree"]');
    await wait();
    assert.equal(select('#tree').hidden, false);
    click('[data-tree-node=desk] [data-tree-action=rename]');
    set('[data-tree-rename-form] input', '测试 <示例>');
    select('[data-tree-rename-form]').dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }));
    assert.ok(select('[data-tree-node=desk] .nx-tree-label').textContent.startsWith('测试 <示例>'));
    click('[data-tree-undo]');
    assert.notEqual(select('[data-tree-node=desk] .nx-tree-label').textContent, '测试 <示例>');
    assert.equal(window.localStorage.length, 0);
    assert.equal(window.sessionStorage.length, 0);
    console.log('PASS homepage entry, isolated sandbox, navigation, list, profile, calendar, tree and undo');
  } finally { dom.window.close(); }
}

run().catch((error) => { console.error(error); process.exitCode = 1; });
