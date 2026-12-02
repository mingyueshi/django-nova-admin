/* Real controls and migrated business pages against demo_workflow_server.py only.
   node django-theme/scripts/test-basic-components-browser.mjs <manifest> [chromium,firefox,webkit] */
import assert from 'node:assert/strict';
import {readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, resolve, join} from 'node:path';

const require = createRequire(new URL('../../ci/visual/package.json', import.meta.url));
const {chromium, firefox, webkit} = require('playwright-core');
const {expect} = require('@playwright/test');
const manifestPath = resolve(process.argv[2]);
const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'));
assert.equal(new URL(manifest.base_url).hostname, '127.0.0.1');
assert.ok(manifest.cookies.admin, 'Use the synthetic workflow harness');
const output = dirname(manifestPath);
mkdirSync(output, {recursive: true});
const reports = [];
const demoUrl = '/admin/catalog/product/workspace/components/';
const secret = 'synthetic-do-not-store-063';
const uploadName = 'synthetic-private-note.txt';
const uploadBody = 'private synthetic attachment content\n';

for (const engine of (process.argv[3] || 'chromium,firefox,webkit').split(',')) {
  const runtime = {chromium, firefox, webkit}[engine];
  assert.ok(runtime, 'Unknown browser engine');
  const report = {engine, steps: []};
  const step = (name, details = {}) => {report.steps.push({name, ...details}); console.log(engine, 'PASS', name);};
  const appData = engine === 'firefox' ? mkdtempSync('/private/tmp/nova-components-firefox-') : null;
  let browser, page;
  try {
    browser = await runtime.launch({headless: true, ...(appData ? {env: {...process.env, CFFIXED_USER_HOME: appData}} : {})});
    report.version = browser.version();
    const context = await browser.newContext({baseURL: manifest.base_url, viewport: {width: 1440, height: 1000},
      locale: 'zh-CN', timezoneId: 'Asia/Shanghai', reducedMotion: 'reduce'});
    await context.addCookies(manifest.cookies.admin);
    page = await context.newPage();
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    const select = async (id, value) => {
      const source = page.locator(id);
      const enhanced = page.locator(`${id} + .nova-choice-control`).getByRole('combobox');
      if (await enhanced.count()) {
        const label = await source.locator('option').evaluateAll((options, value) => options.find(x => x.value === value)?.textContent.trim(), value);
        await enhanced.click();
        await page.getByRole('option', {name: label, exact: true}).click();
      } else await source.selectOption(value);
      await expect(source).toHaveValue(value);
    };
    const submit = async (selector, path = demoUrl) => {
      const [response] = await Promise.all([
        page.waitForResponse(response => response.request().method() === 'POST' && new URL(response.url()).pathname === path),
        page.locator(selector).click(),
      ]);
      return response;
    };
    const mode = async value => {
      const disclosure = page.locator('.nova-appearance');
      if (await disclosure.count() && !(await disclosure.getAttribute('open') !== null)) await disclosure.locator('summary').click();
      await select('#nova-admin-mode', value);
      await page.locator('.nova-theme-switcher button[type=submit]').click();
      if (value === 'native') await expect(page.locator('body')).not.toHaveClass(/nova-admin/);
      else await expect(page.locator('body')).toHaveClass(new RegExp(`nova-mode-${value}`));
    };
    const fillValid = async () => {
      await page.locator('#id_title').fill(`Browser ${engine} replenishment`);
      await select('#id_item', '2');
      await page.locator('#id_quantity').fill('3');
      await page.locator('#id_unit_price').fill('12.50');
      await page.locator('#id_password').fill(secret);
      await page.locator('#id_notes').fill('合成说明 <b>原样文本</b>');
      await page.locator('input[name=priority][value=normal]').check();
      await page.locator('#id_notify').check();
      await page.locator('#id_delivery_date').fill('2027-01-15');
      await page.locator('#id_contact_time').fill('10:30');
      await page.locator('#id_appointment').fill('2027-01-15T11:00');
      await page.locator('#id_attachment').setInputFiles({name: uploadName, mimeType: 'text/plain', buffer: Buffer.from(uploadBody)});
    };

    await page.goto('/admin/catalog/product/');
    await page.locator('.nova-task-menu > summary').click();
    await page.getByRole('link', {name: '基础控件', exact: true}).click();
    await expect(page).toHaveURL(new URL(demoUrl, manifest.base_url).href);
    await expect(page.locator('#component-demo-form')).toBeVisible();
    const fieldSemantics = await page.locator('#component-demo-form').evaluate(form => {
      const controls = [...form.querySelectorAll('input:not([type=hidden]),select,textarea')];
      return {unlabelled: controls.filter(control => !control.labels.length && !control.getAttribute('aria-label')).map(x => x.name),
        missingDescriptions: controls.flatMap(control => (control.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean).filter(id => !document.getElementById(id))),
        readonlyInputs: form.querySelectorAll('input[name^="protected-"],select[name^="protected-"]').length};
    });
    assert.deepEqual(fieldSemantics, {unlabelled: [], missingDescriptions: [], readonlyInputs: 0});
    await expect(page.locator('#id_warehouse')).toBeDisabled();
    await expect(page.locator('#id_title').locator('..').locator('.nova-workspace__required')).toHaveCount(1);
    const wasChecked = await page.locator('#id_notify').isChecked();
    await page.locator('label[for=id_notify]').click();
    assert.equal(await page.locator('#id_notify').isChecked(), !wasChecked);
    step('Discoverable controls keep native labels, required/help semantics, checkbox clicks and protected display');

    await expect(page.locator('#component-disabled')).toBeDisabled();
    await expect(page.locator('#component-disabled-link')).not.toHaveAttribute('href');
    await page.locator('#component-disabled-link').click({force: true});
    await expect(page).toHaveURL(new URL(demoUrl, manifest.base_url).href);
    await expect(page.locator('#component-icon-only')).toHaveAccessibleName('查看商品');
    await expect(page.locator('#component-loading')).toBeEnabled();
    await expect(page.locator('#component-loading')).toHaveAttribute('aria-busy', 'true');
    assert.equal(await page.locator('#component-loading').evaluate(button => new FormData(button.form, button).get('action')), 'busy-preview');
    await page.locator('#component-submit').focus();
    // macOS WebKit's default Tab order skips buttons; Option-Tab includes them.
    await page.keyboard.press(engine === 'webkit' ? 'Alt+Tab' : 'Tab');
    await expect(page.locator('#component-validate')).toBeFocused();
    assert.notEqual(await page.locator('#component-validate').evaluate(button => getComputedStyle(button).outlineStyle), 'none');
    step('Disabled links cannot navigate; loading retains the native submitter value and keyboard focus remains visible');

    await page.locator('#id_title').fill('');
    await page.locator('#id_password').fill(secret);
    const invalid = await submit('#component-submit');
    assert.equal(invalid.status(), 200);
    await expect(page.locator('#id_title')).toHaveAttribute('aria-invalid', 'true');
    await expect(page.locator('#id_password')).toHaveValue('');
    assert.ok(!(await page.content()).includes(secret));
    const descriptions = await page.locator('#id_title').evaluate(input => input.getAttribute('aria-describedby').split(' ').map(id => document.getElementById(id)?.textContent));
    assert.ok(descriptions.length >= 2 && descriptions.every(Boolean));
    step('Invalid POST renders field errors and description targets without echoing a password');

    await fillValid();
    await page.locator('#id_quantity').fill('11');
    await page.locator('input[name=priority][value=urgent]').check();
    assert.equal((await submit('#component-validate')).status(), 200);
    await expect(page.locator('#component-demo-form .errorlist.nonfield')).toContainText('最多 10 件');
    await expect(page.locator('#id_quantity')).toHaveValue('11');
    await page.screenshot({path: join(output, `${engine}-components-errors.png`), fullPage: true});
    step('Cross-field validation preserves submitted values and presents a real non-field error');

    await fillValid();
    const saved = await submit('#component-loading');
    assert.equal(saved.status(), 302);
    assert.equal(saved.request().method(), 'POST');
    await expect(page.locator('#component-demo-receipt')).toBeVisible();
    await expect(page.locator('#component-demo-receipt')).toContainText('action / busy-preview');
    await expect(page.locator('#component-demo-receipt')).toContainText('¥37.50');
    for (const value of [secret, uploadName, uploadBody.trim()]) assert.ok(!(await page.content()).includes(value));
    const receiptText = await page.locator('#component-demo-receipt').innerText();
    await page.reload();
    assert.equal(await page.locator('#component-demo-receipt').innerText(), receiptText);
    step('Loading submission really POSTs its original action and returns a reloadable receipt without upload/password disclosure',
      {method: saved.request().method(), status: saved.status(), receiptAction: 'action / busy-preview'});

    await page.goto(demoUrl);
    const measurements = {};
    for (const appearance of ['light', 'dark']) {
      await mode(appearance);
      await page.setViewportSize({width: 1440, height: 1000});
      const regular = await page.locator('#component-submit').boundingBox();
      const compact = await page.locator('#component-compact').boundingBox();
      const input = await page.locator('#id_title').boundingBox();
      const icon = await page.locator('#component-icon-only').boundingBox();
      assert.equal(Math.round(compact.height), Math.round(Math.max(32, regular.height * .85)));
      assert.equal(Math.round(input.height), Math.round(regular.height));
      assert.equal(Math.round(icon.height), Math.round(regular.height));
      assert.equal(Math.round(icon.width), Math.round(icon.height));
      const dangerContrast = await page.locator('.nova-workspace__button--danger').evaluate(button => {
        const luminance = color => color.match(/[\d.]+/g).slice(0, 3).map(Number).map(x => {
          const v = x / 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
        }).reduce((sum, x, i) => sum + x * [.2126, .7152, .0722][i], 0);
        const css = getComputedStyle(button), fg = luminance(css.color), bg = luminance(css.backgroundColor);
        return (Math.max(fg, bg) + .05) / (Math.min(fg, bg) + .05);
      });
      assert.ok(dangerContrast >= 4.5);
      measurements[appearance] = {regularHeight: regular.height, compactHeight: compact.height, inputHeight: input.height, iconHeight: icon.height, dangerContrast};
      await page.screenshot({path: join(output, `${engine}-components-${appearance}.png`), fullPage: true});
      await page.setViewportSize({width: 390, height: 844});
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      assert.ok((await page.locator('#component-compact').boundingBox()).height >= 44);
      const checkbox = await page.locator('#id_notify').boundingBox();
      const label = await page.locator('label[for=id_notify]').boundingBox();
      assert.ok(Math.abs(checkbox.y + checkbox.height / 2 - label.y - label.height / 2) < 2);
      assert.ok(label.x >= checkbox.x + checkbox.width && label.x - checkbox.x - checkbox.width < 16);
      const panels = await page.locator('#component-demo-form > .nova-workspace__panel').evaluateAll(elements => elements.map(x => {
        const {top, bottom} = x.getBoundingClientRect(); return {top, bottom};
      }));
      assert.ok(panels.length >= 3);
      for (let index = 1; index < panels.length; index++) assert.ok(panels[index].top - panels[index - 1].bottom >= 12);
      await page.screenshot({path: join(output, `${engine}-components-${appearance}-mobile.png`), fullPage: true});
    }
    report.measurements = measurements;
    step('Light/dark and regular/compact controls render at desktop and 390px without document overflow', measurements);
    await page.locator('details').filter({has: page.locator('.nova-workspace__code')}).locator('summary').click();
    await expect(page.locator('.nova-workspace__code').last()).toContainText('{% nova_field form.title %}');
    await expect(page.locator('#component-demo-form')).toHaveCount(1);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    step('Copyable button, BoundField and form examples remain text and fit a narrow page');
    await page.setViewportSize({width: 1440, height: 1000});
    await mode('native');
    await expect(page.locator('link[href*="workspace.css"]')).toHaveCount(0);
    await fillValid();
    assert.equal((await submit('#component-submit')).status(), 302);
    await expect(page.locator('#component-demo-receipt')).toContainText('action / preview');
    await mode('light');
    step('Native appearance keeps real controls and successful POST without the component stylesheet');

    await page.goto('/admin/operations/prices/?sku=NOVA-DEMO-KEYBOARD');
    await page.locator('#id_q').fill('Grid');
    await select('#id_site', 'forest.example.test');
    const [priceRequest] = await Promise.all([
      page.waitForRequest(request => request.isNavigationRequest() && new URL(request.url()).pathname === '/admin/operations/prices/'),
      page.locator('.nova-workspace__filters button[type=submit]').click(),
    ]);
    const params = new URL(priceRequest.url()).searchParams;
    assert.deepEqual([...params.keys()].sort(), ['q', 'site']);
    assert.equal(params.get('site'), 'forest.example.test');
    await expect(page.locator('#id_q')).toHaveValue('Grid');
    await expect(page.locator('#content')).toContainText('Grid');
    step('Migrated price filters send domain values and discard the old SKU on an actual GET');

    await page.goto('/admin/operations/reviews/');
    const reviewLink = page.locator('.nova-workspace__queue-items a').filter({hasText: 'RV-2001'});
    await reviewLink.click();
    const reviewPath = new URL(page.url()).pathname;
    const form = page.locator('form').filter({has: page.locator('input[name=revision]')});
    const revision = await form.locator('input[name=revision]').inputValue();
    await select('#id_decision', 'reviewed');
    await page.locator('#id_note').fill(`Browser ${engine} review`);
    assert.equal((await submit('form:has(input[name=revision]) button[type=submit]', reviewPath)).status(), 200);
    await expect(page.locator('#id_decision')).toHaveAttribute('aria-invalid', 'true');
    await expect(page.locator('input[name=revision]')).toHaveValue(revision);
    await select('#id_decision', 'followup');
    assert.equal((await submit('form:has(input[name=revision]) button[type=submit]', reviewPath)).status(), 302);
    await expect(page.locator('#content')).toContainText(`Browser ${engine} review`);
    step('Migrated review retains revision on business rejection and saves a valid follow-up with a real POST');
    assert.deepEqual(pageErrors, []);
    report.status = 'passed';
  } catch (error) {
    report.status = 'failed'; report.error = error.stack; process.exitCode = 1;
    console.error(engine, error.stack);
    if (page) {
      await page.screenshot({path: join(output, `${engine}-components-failure.png`), fullPage: true}).catch(() => {});
      writeFileSync(join(output, `${engine}-components-failure.html`), await page.content().catch(() => ''));
    }
  } finally {
    if (browser) await browser.close();
    if (appData) {
      try {rmSync(appData, {recursive: true, force: true});}
      catch (error) {if (!['EACCES', 'EPERM'].includes(error.code)) throw error;
        report.retainedTemporaryAppData = appData; console.warn(engine, 'Retained synthetic Firefox app data:', appData);}
    }
    reports.push(report);
    writeFileSync(join(output, `components-${engine}.json`), JSON.stringify(report, null, 2));
  }
}
writeFileSync(join(output, 'components-browser-summary.json'), JSON.stringify(reports, null, 2));
