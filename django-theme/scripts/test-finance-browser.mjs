/* Real browser finance/role workflows, exclusively against demo_workflow_server.py.
   node django-theme/scripts/test-finance-browser.mjs <manifest.json> [chromium,firefox,webkit]
   Start a fresh harness with --with-roles; each engine owns independent synthetic records. */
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
for (const role of ['reader', 'operator', 'approver', 'admin']) assert.ok(manifest.cookies[role], 'Start the harness with --with-roles');
const output = dirname(manifestPath);
mkdirSync(output, {recursive: true});
const engines = (process.argv[3] || 'chromium,firefox,webkit').split(',');
const reports = [];
let failed = false;

for (const engine of engines) {
  const runtime = {chromium, firefox, webkit}[engine];
  assert.ok(runtime, 'Unknown browser engine');
  const report = {engine, steps: [], deniedRequests: [], replayedRequests: []};
  const step = (name, evidence = {}) => {report.steps.push({name, ...evidence}); console.log(engine, 'PASS', name);};
  const appData = engine === 'firefox' ? mkdtempSync('/private/tmp/nova-firefox-appdata-') : null;
  let browser, page;
  const errors = [];
  try {
    browser = await runtime.launch({headless: true,
      ...(appData ? {env: {...process.env, CFFIXED_USER_HOME: appData}} : {})});
    report.version = browser.version();
    const fixture = manifest.fixtures[engine].finance;
    assert.ok(fixture, 'Missing independent finance fixture');
    const contexts = {};
    const pages = {};
    for (const role of ['admin', 'reader', 'operator', 'approver']) {
      const context = await browser.newContext({baseURL: manifest.base_url, viewport: {width: 1440, height: 1000},
        locale: 'zh-CN', timezoneId: 'Asia/Shanghai', reducedMotion: 'reduce'});
      await context.addCookies(manifest.cookies[role]);
      contexts[role] = context;
      pages[role] = await context.newPage();
      pages[role].on('pageerror', error => errors.push(`${role}: ${error.message}`));
    }
    const state = async () => {
      const response = await contexts.admin.request.get(`/__review__/state/${engine}/`);
      assert.equal(response.status(), 200);
      return (await response.json()).finance;
    };
    const browserPost = async (browserPage, url, fields = {}) => browserPage.evaluate(async ({url, fields}) => {
      const token = fields.csrfmiddlewaretoken || document.querySelector('input[name="csrfmiddlewaretoken"]')?.value;
      if (!token) throw Error('A saved form or the current page must provide the CSRF token before this real browser POST');
      const response = await fetch(url, {method: 'POST', credentials: 'same-origin',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: new URLSearchParams({...fields, csrfmiddlewaretoken: token})});
      return {status: response.status, body: await response.text()};
    }, {url, fields});
    const replayWithoutDomCsrf = async (browserPage, url, fields, operation) => {
      assert.ok(fields.csrfmiddlewaretoken, 'The saved form must contain its original CSRF token');
      assert.ok(fields.token, 'The saved form must contain its original business confirmation signature');
      // Default details may include appearance/logout tokens. Remove only test DOM
      // inputs to reproduce a read-only page without any rendered CSRF token.
      const csrfInputs = browserPage.locator('input[name="csrfmiddlewaretoken"]');
      const removedCsrfInputs = await csrfInputs.count();
      await csrfInputs.evaluateAll(inputs => inputs.forEach(input => input.remove()));
      await expect(csrfInputs).toHaveCount(0);
      const requests = [];
      const endpoint = new URL(url, manifest.base_url).href;
      const observe = request => {
        if (request.method() === 'POST' && request.url() === endpoint) requests.push(request);
      };
      browserPage.on('request', observe);
      let response;
      try {
        await assert.rejects(browserPost(browserPage, url), /A saved form or the current page must provide the CSRF token/);
        assert.equal(requests.length, 0, 'Missing both CSRF sources must fail before sending a request');
        response = await browserPost(browserPage, url, fields);
      } finally {
        browserPage.off('request', observe);
      }
      assert.equal(requests.length, 1, 'The saved form must actually send exactly one replay POST');
      const sent = new URLSearchParams(requests[0].postData());
      assert.equal(sent.get('csrfmiddlewaretoken'), fields.csrfmiddlewaretoken);
      assert.equal(sent.get('token'), fields.token);
      assert.equal(response.status, 200);
      assert.ok(response.body.includes('记录已更新'), 'The replay must reach business validation, not CSRF rejection');
      report.replayedRequests.push({operation, endpoint: url, method: requests[0].method(), postCount: requests.length,
        removedCsrfInputs, renderedCsrfInputsAtReplay: 0, csrfSource: 'savedFormData', csrfMatchesSnapshot: true,
        businessSignatureMatchesSnapshot: true, missingCsrfBlockedBeforeRequest: true,
        status: response.status, staleFormRejected: true});
      return response;
    };
    const actionNames = async browserPage => (await browserPage.locator('select[name="action"] option')
      .evaluateAll(nodes => nodes.map(node => node.value).filter(Boolean))).sort();
    const receiptDetail = `/admin/operations/paymentreceipt/${fixture.receipt}/change/`;
    const receiptConfirm = `/admin/operations/paymentreceipt/${fixture.receipt}/confirm/`;
    const paidDetail = `/admin/operations/saleorder/${fixture.paid_order}/change/`;
    const paidRefund = `/admin/operations/saleorder/${fixture.paid_order}/refund/`;
    const deliveredDetail = `/admin/operations/saleorder/${fixture.delivered_order}/change/`;
    const deliveredRefund = `/admin/operations/saleorder/${fixture.delivered_order}/refund/`;
    const initial = await state();
    assert.equal(Number(initial.account.balance), 70);
    assert.equal(initial.product.stock, 19);
    assert.deepEqual(initial.holding, [{quantity: 1}]);
    assert.equal(initial.events.length, 0);
    assert.equal(initial.refunds.length, 0);
    assert.equal(initial.commissions.length, 0);

    for (const role of ['reader', 'operator', 'approver']) {
      page = pages[role];
      await page.goto('/admin/');
      for (const model of ['operations/saleorder', 'operations/paymentreceipt', 'catalog/productcollection']) {
        assert.ok(await page.locator(`a[href="/admin/${model}/"]`).count(), `${role}: ${model} must be discoverable`);
      }
      assert.equal(await page.locator('a[href="/admin/auth/user/"]').count(), 0);
      assert.equal((await contexts[role].request.get(`/__review__/state/${engine}/`)).status(), 403);
      await page.goto('/admin/operations/saleorder/');
      assert.deepEqual(await actionNames(page), role === 'operator' ? ['cancel', 'dispatch', 'pay'] : []);
      await page.goto('/admin/operations/paymentreceipt/');
      assert.deepEqual(await actionNames(page), role === 'approver' ? ['reconcile'] : []);
      await page.goto('/admin/catalog/productcollection/');
      assert.equal(await page.locator('.object-tools a.addlink').count(), role === 'operator' ? 1 : 0);
      for (const [detail, endpoint] of [[receiptDetail, receiptConfirm], [paidDetail, paidRefund]]) {
        await page.goto(detail);
        const link = page.locator(`#content a[href="${endpoint}"]`);
        if (role === 'approver') await expect(link).toBeVisible();
        else {
          await expect(link).toHaveCount(0);
          const denied = await browserPost(page, endpoint, {confirmed: 'on', token: 'untrusted', reason: 'not authorized'});
          assert.equal(denied.status, 403, `${role} must not POST ${endpoint}`);
          assert.ok(!denied.body.includes('CSRF verification failed'), 'A missing CSRF token must not masquerade as role denial');
          report.deniedRequests.push({role, endpoint, status: denied.status, csrfFromRenderedPage: true});
        }
      }
      if (role !== 'operator') {
        const denied = await browserPost(page, '/admin/operations/topup/add/', {});
        assert.equal(denied.status, 403);
        report.deniedRequests.push({role, endpoint: '/admin/operations/topup/add/', status: 403, csrfFromRenderedPage: true});
      }
      await page.screenshot({path: join(output, `${engine}-finance-${role}.png`), fullPage: true});
      step(`${role} sees the shared chain with role-specific navigation/actions and real POST denial`);
    }
    assert.deepEqual(await state(), initial);
    step('Unauthorized browser requests preserve all finance records');

    page = pages.approver;
    await page.goto(receiptDetail);
    await page.locator(`#content a[href="${receiptConfirm}"]`).click();
    await expect(page.locator('#id_amount')).toHaveValue('20.00');
    await page.locator('#id_amount').fill('19.00');
    await page.locator('#id_evidence_reference').fill(`BROWSER-CONFIRM-${engine}`);
    await page.locator('#id_note').fill('Synthetic channel confirmation from the real browser.');
    await page.locator('#id_confirmed').check();
    await page.locator('#content-main form :is(button,input)[type="submit"]').click();
    await expect(page.locator('#content-main .errorlist')).toContainText('确认实收金额与充值订单应收金额不符');
    assert.deepEqual(await state(), initial);
    await page.screenshot({path: join(output, `${engine}-confirmation-mismatch.png`), fullPage: true});
    step('Mismatched confirmation amount is rejected in the real form without changing evidence');

    await page.locator('#id_amount').fill('20.00');
    await page.locator('#id_confirmed').check();
    const confirmationData = await page.locator('#content-main form').evaluate(form => Object.fromEntries(new FormData(form)));
    await page.locator('#content-main form :is(button,input)[type="submit"]').click();
    await expect(page).toHaveURL(new URL(receiptDetail, manifest.base_url).href);
    const confirmed = await state();
    assert.equal(Number(confirmed.account.balance), 90);
    assert.equal(Number(confirmed.receipt.amount), 0);
    assert.equal(confirmed.receipt.confirmed, false);
    assert.equal(confirmed.receipt.result, 'credited');
    assert.equal(confirmed.events.length, 1);
    assert.equal(Number(confirmed.events[0].amount), 20);
    assert.equal(confirmed.events[0].previous_result, 'unconfirmed');
    assert.equal(confirmed.ledger.length, initial.ledger.length + 1);
    assert.equal(confirmed.commissions.length, 1);
    assert.equal(Number(confirmed.commissions[0].amount), 2);
    step('Confirmation adds one event, credit and topup commission while the original 0/unconfirmed evidence remains');
    const repeatedConfirmation = await replayWithoutDomCsrf(page, receiptConfirm, confirmationData, 'confirmation');
    assert.equal(repeatedConfirmation.status, 200);
    assert.ok(repeatedConfirmation.body.includes('记录已更新'));
    assert.deepEqual(await state(), confirmed);
    step('Replayed confirmation form cannot credit the account twice');

    await page.goto(paidDetail);
    await page.locator(`#content a[href="${paidRefund}"]`).click();
    await expect(page.locator('#id_confirmed')).toBeVisible();
    await page.getByRole('link', {name: '取消并返回原单', exact: true}).click();
    await expect(page).toHaveURL(new URL(paidDetail, manifest.base_url).href);
    assert.deepEqual(await state(), confirmed);
    step('Cancelling the paid-order refund preview performs no write');

    await page.locator(`#content a[href="${paidRefund}"]`).click();
    await page.locator('#id_reason').fill('Synthetic full refund before shipment.');
    await page.locator('#id_confirmed').check();
    const refundData = await page.locator('#content-main form').evaluate(form => Object.fromEntries(new FormData(form)));
    await page.screenshot({path: join(output, `${engine}-refund-confirm.png`), fullPage: true});
    await page.locator('#content-main form :is(button,input)[type="submit"]').click();
    await expect(page).toHaveURL(new URL(paidDetail, manifest.base_url).href);
    const refunded = await state();
    assert.equal(Number(refunded.account.balance), 110);
    assert.equal(refunded.product.stock, 19);
    assert.deepEqual(refunded.holding, [{quantity: 1}]);
    assert.equal(refunded.orders.find(order => order.pk === fixture.paid_order).state, 'refunded');
    assert.equal(refunded.refunds.length, 1);
    assert.equal(refunded.refunds[0].kind, 'refund');
    assert.equal(refunded.refunds[0].quantity, 0);
    assert.deepEqual(refunded.commissions, confirmed.commissions);
    assert.deepEqual(refunded.promoter, confirmed.promoter);
    assert.deepEqual(refunded.ledger.slice(0, confirmed.ledger.length), confirmed.ledger);
    step('Paid-order refund returns exactly 20 with original debit, stock, holding and topup commission preserved');
    const repeatedRefund = await replayWithoutDomCsrf(page, paidRefund, refundData, 'refund');
    assert.equal(repeatedRefund.status, 200);
    assert.ok(repeatedRefund.body.includes('记录已更新'));
    assert.deepEqual(await state(), refunded);
    await page.goto(paidRefund);
    await expect(page.locator('#content-main form')).toHaveCount(0);
    await expect(page.locator('#content-main')).toContainText('当前状态不能再执行此操作');
    step('Replayed refund form changes nothing; terminal-state URL has no submit form');

    await page.goto(deliveredDetail);
    await page.locator(`#content a[href="${deliveredRefund}"]`).click();
    await expect(page.locator('#content-main')).toContainText('从会员持有量收回 1 件');
    await page.locator('#id_reason').fill('Synthetic full return after shipment.');
    await page.locator('#id_confirmed').check();
    const returnData = await page.locator('#content-main form').evaluate(form => Object.fromEntries(new FormData(form)));
    await page.locator('#content-main form :is(button,input)[type="submit"]').click();
    await expect(page).toHaveURL(new URL(deliveredDetail, manifest.base_url).href);
    const returned = await state();
    assert.equal(Number(returned.account.balance), 120);
    assert.equal(returned.product.stock, 20);
    assert.deepEqual(returned.holding, [{quantity: 0}]);
    assert.equal(returned.orders.find(order => order.pk === fixture.delivered_order).state, 'returned');
    const evidence = returned.refunds.find(refund => refund.order_id === fixture.delivered_order);
    assert.equal(evidence.kind, 'return');
    assert.equal(Number(evidence.amount), 10);
    assert.deepEqual([evidence.quantity, evidence.stock_before, evidence.stock_after, evidence.held_before, evidence.held_after], [1, 19, 20, 1, 0]);
    assert.deepEqual(returned.commissions, confirmed.commissions);
    assert.deepEqual(returned.promoter, confirmed.promoter);
    assert.deepEqual(returned.ledger.slice(0, refunded.ledger.length), refunded.ledger);
    const repeatedReturn = await replayWithoutDomCsrf(page, deliveredRefund, returnData, 'return');
    assert.equal(repeatedReturn.status, 200);
    assert.ok(repeatedReturn.body.includes('记录已更新'));
    assert.deepEqual(await state(), returned);
    await page.screenshot({path: join(output, `${engine}-return-receipt.png`), fullPage: true});
    step('Delivered return restores one held unit and 10 balance atomically; repeated request and sales refunds leave commission unchanged');
    assert.deepEqual(errors, []);
    report.finalState = returned;
    report.status = 'passed';
  } catch (error) {
    report.status = 'failed';
    report.error = error.stack;
    failed = true;
    console.error(engine, error.stack);
    if (page) {
      await page.screenshot({path: join(output, `${engine}-finance-failure.png`), fullPage: true}).catch(() => {});
      writeFileSync(join(output, `${engine}-finance-failure.html`), await page.content().catch(() => ''));
    }
  } finally {
    if (browser) await browser.close();
    if (appData) {
      try {rmSync(appData, {recursive: true, force: true});}
      catch (error) {
        if (!['EACCES', 'EPERM'].includes(error.code)) throw error;
        report.cleanup = {retainedTemporaryDirectory: appData, code: error.code};
        console.warn(engine, 'Temporary Firefox app data retained:', appData, error.code);
      }
    }
    reports.push(report);
    writeFileSync(join(output, `finance-${engine}.json`), JSON.stringify(report, null, 2));
  }
}
writeFileSync(join(output, 'finance-browser-summary.json'), JSON.stringify(reports, null, 2));
if (failed) process.exitCode = 1;
