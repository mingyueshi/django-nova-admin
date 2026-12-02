/* Real browser requests against demo_workflow_server.py; never target a live site.
   node django-theme/scripts/test-demo-browser.mjs <manifest.json> [chromium,firefox,webkit]
   Uses the repository's pinned ci/visual Playwright installation. */
import assert from 'node:assert/strict';
import {readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, resolve, join} from 'node:path';

const require = createRequire(new URL('../../ci/visual/package.json', import.meta.url));
const {chromium, firefox, webkit} = require('playwright-core');
const {expect} = require('@playwright/test');
const manifestPath = resolve(process.argv[2]);
const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'));
assert.equal(new URL(manifest.base_url).hostname, '127.0.0.1', 'Only the synthetic loopback harness is allowed');
const output = dirname(manifestPath);
mkdirSync(output, {recursive: true});
const engines = (process.argv[3] || 'chromium,firefox,webkit').split(',');
const reports = [];

for (const engine of engines) {
  const runtime = {chromium, firefox, webkit}[engine];
  assert.ok(runtime, 'Unknown browser engine');
  const appData = engine === 'firefox' ? mkdtempSync('/private/tmp/nova-firefox-appdata-') : null;
  const browser = await runtime.launch({headless: true,
    ...(appData ? {env: {...process.env, CFFIXED_USER_HOME: appData}} : {})});
  const context = await browser.newContext({baseURL: manifest.base_url, viewport: {width: 1440, height: 1000},
    locale: 'zh-CN', timezoneId: 'Asia/Shanghai', reducedMotion: 'reduce'});
  await context.addCookies(manifest.cookies.admin);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const report = {engine, version: browser.version(), steps: [], payloads: []};
  const step = (name, evidence = {}) => {report.steps.push({name, ...evidence}); console.log(engine, 'PASS', name);};
  const fixture = manifest.fixtures[engine];
  const setStageDate = async (index, value) => {
    await page.locator(`#stages-${index} .field-due_on .nova-datetime-trigger`).click();
    const dialog = page.locator('dialog[open]');
    await dialog.locator('input').first().fill(value);
    await dialog.locator('[data-apply]').click();
  };
  const list = '/admin/catalog/product/?' + new URLSearchParams({q: fixture.query, o: '1'});
  const state = async () => (await context.request.get(`/__review__/state/${engine}/`)).json();
  const unchanged = async () => {
    const current = await state();
    assert.deepEqual(current.products.map(row => row.pk), fixture.ids);
    assert.ok(current.products.every(row => row.stock === 25 && !row.featured));
    return current;
  };
  page.on('request', request => {
    if (request.method() !== 'POST' || new URL(request.url()).pathname !== '/admin/catalog/product/') return;
    const data = new URLSearchParams(request.postData() || '');
    report.payloads.push({selected: data.getAll('_selected_action').sort(), select_across: data.get('select_across'),
      action: data.get('action'), save: data.has('_save'), confirmed: data.get('post'),
      stocks: [...data].filter(([name]) => /^form-\d+-stock$/.test(name))});
  });
  try {
    const pickAcrossPages = async () => {
      await page.goto(list);
      await page.locator(`.action-select[value="${fixture.ids[0]}"]`).check();
      await page.getByRole('button', {name: '2', exact: true}).click();
      await page.locator(`.action-select[value="${fixture.ids[20]}"]`).check();
      await expect(page.locator('.nova-list-selection-count')).toContainText('2');
      await page.locator('input[name$="-stock"]').first().fill('777');
      await page.locator('select[name="action"]').selectOption('delete_selected');
    };
    await pickAcrossPages();
    let warning = '';
    page.once('dialog', async dialog => {warning = dialog.message(); await dialog.dismiss();});
    await page.locator('button[name="index"]').first().click();
    await page.waitForTimeout(150); // A cancelled native confirm must emit no request.
    assert.ok(warning.length > 10);
    assert.equal(report.payloads.length, 0);
    assert.deepEqual((await unchanged()).recycled, []);
    await expect(page.locator('input[name$="-stock"]').first()).toHaveValue('777');
    step('Native unsaved warning cancellation sends no POST and keeps edits', {warning});

    page.once('dialog', dialog => dialog.accept());
    await page.locator('button[name="index"]').first().click();
    await expect(page.locator('input[name="post"][value="yes"]')).toBeAttached();
    const ids = [fixture.ids[0], fixture.ids[20]].map(String).sort();
    assert.deepEqual(report.payloads.at(-1).selected, ids);
    assert.equal(report.payloads.at(-1).select_across, '0');
    assert.equal(report.payloads.at(-1).save, false);
    assert.ok(report.payloads.at(-1).stocks.some(([, value]) => value === '777'));
    assert.deepEqual((await unchanged()).recycled, []);
    await page.screenshot({path: join(output, `${engine}-bulk-confirm.png`), fullPage: true});
    await page.locator('.cancel-link').click();
    assert.deepEqual((await unchanged()).recycled, []);
    step('Cross-page manual IDs reach native confirmation; cancel changes nothing', {ids});

    await pickAcrossPages();
    page.once('dialog', dialog => dialog.accept());
    await page.locator('button[name="index"]').first().click();
    await expect(page.locator('input[name="post"][value="yes"]')).toBeAttached();
    await page.locator('#content form [type="submit"]').click();
    await expect(page.locator('#result_list')).toBeVisible();
    assert.deepEqual((await unchanged()).recycled, ids.map(Number));
    assert.deepEqual(report.payloads.at(-1).selected, ids);
    assert.equal(report.payloads.at(-1).confirmed, 'yes');
    step('Confirmed action touches exactly the selected two objects; editable values remain unsaved');

    await page.goto(list);
    await page.locator('#action-toggle').check();
    await page.locator('.nova-list-select-matches').click();
    await page.locator('select[name="action"]').selectOption('delete_selected');
    await page.locator('button[name="index"]').first().click();
    await expect(page.locator('input[name="post"][value="yes"]')).toBeAttached();
    assert.equal(report.payloads.at(-1).select_across, '1');
    await page.locator('.cancel-link').click();
    assert.deepEqual((await unchanged()).recycled, ids.map(Number));
    step('Native all-matching selection uses select_across=1 and confirmation can be cancelled');

    await page.goto('/admin/catalog/product/add/');
    const popupPromise = page.waitForEvent('popup');
    await page.locator('#add_id_category').click();
    const popup = await popupPromise;
    await popup.locator('#id_name').fill(`Popup category ${engine}`);
    await popup.locator('#id_slug').fill(`popup-category-${engine}`);
    await Promise.all([popup.waitForEvent('close'), popup.locator('[name="_save"]').click()]);
    await expect(page.locator('#id_category option:checked')).toHaveText(`Popup category ${engine}`);
    await expect(page.locator('#select2-id_category-container')).toContainText(`Popup category ${engine}`);
    const categoryId = await page.locator('#id_category').inputValue();
    await page.locator('#id_name').fill(`Popup linked product ${engine}`);
    await page.locator('#id_sku').fill(`POPUP-SELECT2-${engine.toUpperCase()}`);
    await page.locator('#id_price').fill('9.99');
    await page.locator('#id_stock').fill('5');
    await page.locator('[name="_continue"]').click();
    await expect(page.locator('#id_category')).toHaveValue(categoryId);
    step('Select2 popup creates a category, closes, fills back and persists the ForeignKey', {categoryId});

    await page.goto('/admin/catalog/productcollection/910001/change/');
    await page.locator('#id_title').fill(`Browser collection ${engine}`);
    await page.locator('[name="_saveasnew"]').click();
    await expect(page.locator('#id_title')).toHaveValue(`Browser collection ${engine}`);
    assert.ok(!page.url().includes('/910001/'));
    const cloneUrl = page.url();
    await page.getByRole('tab', {name: '执行阶段', exact: true}).click();
    const memberPopupPromise = page.waitForEvent('popup');
    await page.locator('#add_id_stages-0-owner').click();
    const memberPopup = await memberPopupPromise;
    await memberPopup.locator('#id_name').fill(`Popup owner ${engine}`);
    await memberPopup.locator('#id_member_code').fill(`POPUP-${engine.toUpperCase()}`);
    await memberPopup.locator('#id_joined_at').fill('2026-09-24');
    await Promise.all([memberPopup.waitForEvent('close'), memberPopup.locator('[name="_save"]').click()]);
    await expect(page.locator('#id_stages-0-owner option:checked')).toHaveText(`Popup owner ${engine}`);
    const ownerId = await page.locator('#id_stages-0-owner').inputValue();
    await page.locator('[name="_continue"]').click();
    await page.getByRole('tab', {name: '执行阶段', exact: true}).click();
    await expect(page.locator('#id_stages-0-owner')).toHaveValue(ownerId);
    step('Native ForeignKey popup fills the StackedInline owner and persists it', {ownerId});

    await page.getByRole('tab', {name: '商品选择', exact: true}).click();
    await expect(page.locator('.selector.stacked')).toBeVisible();
    const previousRawId = await page.locator('#id_featured_product').inputValue();
    const lookupPromise = page.waitForEvent('popup');
    await page.locator('#lookup_id_featured_product').click();
    const lookup = await lookupPromise;
    await lookup.locator('.object-tools .addlink').click();
    await lookup.locator('#id_name').fill(`Raw ID created ${engine}`);
    await lookup.locator('#id_sku').fill(`POPUP-RAW-${engine.toUpperCase()}`);
    await lookup.locator('#id_price').fill('3.45');
    await lookup.locator('#id_stock').fill('2');
    await Promise.all([lookup.waitForEvent('close'), lookup.locator('[name="_save"]').click()]);
    await expect(page.locator('#id_featured_product')).toHaveValue(/^\d+$/);
    const rawId = await page.locator('#id_featured_product').inputValue();
    assert.notEqual(rawId, previousRawId, 'The newly created object must replace the previous raw ID');
    const rawObject = await context.request.get(`/admin/catalog/product/${rawId}/change/`);
    assert.ok((await rawObject.text()).includes(`POPUP-RAW-${engine.toUpperCase()}`));
    await page.screenshot({path: join(output, `${engine}-raw-popup.png`), fullPage: true});
    // A new raw-ID product is not yet in this collection. Keep the business
    // validation, then choose it from the refreshed native M2M candidates.
    await page.locator('[name="_continue"]').click();
    await expect(page.locator('.field-featured_product .errorlist')).toContainText('主推商品须包含在专题商品中');
    await expect(page.locator('#id_featured_product')).toHaveValue(rawId);
    await page.locator('#id_products_from').selectOption(rawId);
    await page.locator('#id_products_add').click();
    await page.locator('[name="_continue"]').click();
    await expect(page.locator('#id_featured_product')).toHaveValue(rawId);
    await page.getByRole('tab', {name: '商品选择', exact: true}).click();
    await expect(page.locator(`#id_products_to option[value="${rawId}"]`)).toBeAttached();
    const persistedCollections = (await state()).collections;
    assert.equal(persistedCollections.length, 1);
    const persistedCollection = persistedCollections[0];
    assert.equal(persistedCollection.featured_product_id, Number(rawId));
    assert.ok(persistedCollection.product_ids.includes(Number(rawId)));
    step('Raw-ID popup fills the new object; membership validation, M2M choice and database save complete', {rawId});
    await page.getByRole('tab', {name: '执行阶段', exact: true}).click();
    const before = Number(await page.locator('#id_stages-TOTAL_FORMS').inputValue());
    await page.locator('#stages-group .add-row a').click();
    await expect(page.locator('#id_stages-TOTAL_FORMS')).toHaveValue(String(before + 1));
    await page.locator(`#stages-${before} .inline-deletelink`).click();
    await expect(page.locator('#id_stages-TOTAL_FORMS')).toHaveValue(String(before));
    await page.getByRole('tab', {name: '协作备注', exact: true}).click();
    const notes = 'catalog-contentnote-content_type-object_id';
    const noteCount = Number(await page.locator(`#id_${notes}-TOTAL_FORMS`).inputValue());
    await page.locator(`#${notes}-group .add-row a`).click();
    await expect(page.locator(`#id_${notes}-TOTAL_FORMS`)).toHaveValue(String(noteCount + 1));
    await page.locator(`#${notes}-${noteCount} .inline-deletelink`).click();
    await expect(page.locator(`#id_${notes}-TOTAL_FORMS`)).toHaveValue(String(noteCount));
    const tab = page.getByRole('tab', {name: '协作备注', exact: true});
    await tab.focus();
    await page.keyboard.press('ArrowLeft');
    await expect(page.getByRole('tab', {name: '执行阶段', exact: true})).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('tabpanel', {name: '执行阶段', exact: true})).toBeVisible();
    step('Stacked/Generic dynamic rows add and remove; tab navigation works from the keyboard');

    const originalStages = Number(await page.locator('#id_stages-INITIAL_FORMS').inputValue());
    await page.locator('#stages-group .add-row a').click();
    await page.locator(`#id_stages-${before}-title`).fill(`Dynamic stage ${engine}`);
    await page.locator(`#id_stages-${before}-owner`).selectOption(ownerId);
    await setStageDate(before, '2026/10/02');
    await page.getByRole('tab', {name: '专题安排', exact: true}).click();
    await page.locator('[name="_continue"]').click();
    await expect(page.getByRole('tab', {name: '执行阶段', exact: true})).toHaveAttribute('aria-selected', 'true');
    await expect(page.locator(`#stages-${before} .field-due_on .nova-datetime-trigger`)).toBeFocused();
    await expect(page.locator('#stages-group .errorlist')).toContainText('计划完成日期须在专题开始与结束日期之间');
    await page.screenshot({path: join(output, `${engine}-inline-error.png`), fullPage: true});
    await setStageDate(before, '2026/09/30');
    await page.getByRole('tab', {name: '协作备注', exact: true}).click();
    const originalNotes = Number(await page.locator(`#id_${notes}-INITIAL_FORMS`).inputValue());
    const newNote = Number(await page.locator(`#id_${notes}-TOTAL_FORMS`).inputValue());
    await page.locator(`#${notes}-group .add-row a`).click();
    await page.locator(`#id_${notes}-${newNote}-title`).fill(`Dynamic note ${engine}`);
    await page.getByRole('tab', {name: '专题安排', exact: true}).click();
    await page.locator('[name="_continue"]').click();
    await expect(page.getByRole('tab', {name: '协作备注', exact: true})).toHaveAttribute('aria-selected', 'true');
    await expect(page.locator(`#id_${notes}-${newNote}-body`)).toBeFocused();
    await page.locator(`#id_${notes}-${newNote}-body`).fill('Synthetic browser workflow correction.');
    await page.locator('[name="_continue"]').click();
    await expect(page.locator('#id_stages-INITIAL_FORMS')).toHaveValue(String(originalStages + 1));
    await expect(page.locator(`#id_${notes}-INITIAL_FORMS`)).toHaveValue(String(originalNotes + 1));
    step('New Stacked/Generic rows fail validation, reveal and focus their tabs, then save after correction');

    await page.goto('/admin/catalog/productcollection/');
    const dateFilter = page.locator('#changelist-filter > details[data-nova-date-hierarchy]');
    await expect(dateFilter).toBeVisible();
    await expect(dateFilter.locator(':scope > summary')).toBeVisible();
    const dateLink = dateFilter.locator('ul > li > a[href*="starts_on__month"]').first();
    await dateLink.click();
    assert.ok(new URL(page.url()).searchParams.has('starts_on__month'));
    await page.setViewportSize({width: 390, height: 844});
    await page.goto(cloneUrl);
    const dimensions = await page.evaluate(() => ({width: innerWidth, scroll: document.documentElement.scrollWidth}));
    assert.ok(dimensions.scroll <= dimensions.width + 1, JSON.stringify(dimensions));
    await page.screenshot({path: join(output, `${engine}-collection-mobile.png`), fullPage: true});
    step('Date hierarchy is discoverable and narrow collection form has no document overflow');
    assert.deepEqual(errors, []);
    report.status = 'passed';
  } catch (error) {
    report.status = 'failed';
    report.error = error.stack;
    await page.screenshot({path: join(output, `${engine}-failure.png`), fullPage: true}).catch(() => {});
    writeFileSync(join(output, `${engine}-failure.html`), await page.content());
    throw error;
  } finally {
    await browser.close();
    if (appData) {
      try { rmSync(appData, {recursive: true, force: true}); }
      catch (error) {
        if (!['EACCES', 'EPERM'].includes(error.code)) throw error;
        report.cleanup = {retainedTemporaryAppData: appData, reason: error.code};
        console.warn(`Retained synthetic Firefox app data ${appData}: ${error.code}; system permissions unchanged.`);
      }
    }
    reports.push(report);
    writeFileSync(join(output, `browser-${engine}.json`), JSON.stringify(report, null, 2));
  }
}
writeFileSync(join(output, 'browser-summary.json'), JSON.stringify(reports, null, 2));
