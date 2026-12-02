/* Real list layout/GET contracts. Use demo_workflow_server.py's in-memory fixture.
   node django-theme/scripts/test-filter-sidebar-browser.mjs <manifest> [chromium,firefox,webkit] */
import assert from 'node:assert/strict';
import {readFileSync, writeFileSync, mkdtempSync, rmSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, resolve} from 'node:path';
const require = createRequire(new URL('../../ci/visual/package.json', import.meta.url));
const runtimes = require('playwright-core');
const {expect} = require('@playwright/test');
const manifestPath = resolve(process.argv[2]);
const fixture = JSON.parse(readFileSync(manifestPath, 'utf8'));
assert.equal(new URL(fixture.base_url).hostname, '127.0.0.1');
assert.ok(fixture.cookies.admin, 'Requires the synthetic workflow harness');
const output = dirname(manifestPath);
const routes = [
  '/admin/catalog/product/', '/admin/catalog/memberprofile/', '/admin/operations/topup/',
  '/admin/catalog/product/workspace/', '/admin/catalog/product/workspace/checklist/',
  '/admin/operations/prices/', '/admin/operations/catalogue/', '/admin/operations/orders/',
  '/admin/catalog/product/analysis/?days=30',
];
for (const engine of (process.argv[3] || 'chromium,firefox,webkit').split(',')) {
  assert.ok(['chromium', 'firefox', 'webkit'].includes(engine));
  const report = {engine, layouts: [], steps: []};
  const appData = engine === 'firefox' ? mkdtempSync('/private/tmp/nova-sidebar-firefox-') : null;
  const browser = await runtimes[engine].launch({headless: true, ...(appData ? {env: {...process.env, CFFIXED_USER_HOME: appData}} : {})});
  report.version = browser.version();
  try {
    const context = await browser.newContext({baseURL: fixture.base_url, viewport: {width: 1440, height: 1000}, locale: 'zh-CN', reducedMotion: 'reduce'});
    await context.addCookies(fixture.cookies.admin);
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto('/admin/');
    const analysis = new URL(await page.locator('.nova-chart-analysis-link').first().getAttribute('href'), fixture.base_url);
    routes[8] = analysis.pathname + analysis.search;
    const step = name => {report.steps.push(name); console.log(engine, 'PASS', name);};
    for (const width of [1440, 1024, 390]) {
      await page.setViewportSize({width, height: 1000});
      for (const route of routes) {
        const response = await page.goto(route);
        assert.equal(response.status(), 200, route);
        const sidebar = page.locator('#changelist-filter, .nova-workspace__filter-sidebar');
        await expect(sidebar).toBeVisible();
        const geometry = await page.evaluate(() => {
          const side = document.querySelector('#changelist-filter, .nova-workspace__filter-sidebar');
          const main = document.querySelector('#changelist-form, .nova-workspace__list-main');
          const rect = node => {const r=node.getBoundingClientRect(); return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width};};
          return {side:rect(side),main:rect(main),overflow:document.documentElement.scrollWidth-innerWidth,
            owners:[...side.querySelectorAll('input,select,button')].filter(x=>x.name).map(x=>({name:x.name,method:x.form?.method})),
            nestedForms:document.querySelectorAll('form form').length};
        });
        assert.equal(geometry.nestedForms, 0);
        assert.ok(geometry.overflow <= 1, `${route} ${width} page overflow: ${geometry.overflow}`);
        if (width === 1440 || (width === 1024 && route === routes[0]) || (width === 1024 && route === routes[1]) || (width === 1024 && route === routes[2])) {
          assert.ok(geometry.side.x >= geometry.main.right, `${route} ${width}: right sidebar`);
        } else {
          assert.ok(Math.abs(geometry.side.x - geometry.main.x) <= 2, `${route}: single column`);
        }
        assert.ok(geometry.owners.every(x => x.method === 'get'), `${route}: filter form owners`);
        if (route === '/admin/operations/prices/') {
          const prices = await page.locator('.ops-offers').evaluate(table => ({
            amounts: [...table.querySelectorAll('tbody td:nth-child(n+2):nth-child(-n+4)')].map(cell => {
              const range = document.createRange();
              range.selectNodeContents(cell);
              return {text: cell.textContent.trim(), lines: range.getClientRects().length};
            }),
            tableWidth: table.getBoundingClientRect().width,
            scrollWidth: table.parentElement.scrollWidth,
            visibleWidth: table.parentElement.clientWidth,
            keyboardScrollable: table.parentElement.tabIndex === 0,
            mobileLabels: [...table.querySelectorAll('td[data-label]')].every(cell =>
              getComputedStyle(cell, '::before').content === '"' + cell.dataset.label + '"'),
          }));
          assert.ok(prices.amounts.some(item => /[0-9]/.test(item.text)));
          assert.ok(prices.amounts.every(item => item.lines === 1), 'Monetary values must remain on one line');
          assert.ok(prices.keyboardScrollable);
          if (width > 600) {
            assert.ok(prices.tableWidth >= 640, 'Readable desktop quote table');
            const scroll = page.locator('.ops-scroll:has(.ops-offers)');
            await scroll.focus();
            await scroll.press('ArrowRight');
            await expect.poll(() => scroll.evaluate(node => node.scrollLeft)).toBeGreaterThan(0);
            prices.keyboardOffset = await scroll.evaluate(node => node.scrollLeft);
            await scroll.evaluate(node => node.scrollTo({left: 0, behavior: 'instant'}));
          } else assert.ok(prices.mobileLabels, 'Mobile data labels remain intact');
          geometry.prices = prices;
        }
        report.layouts.push({route, width, ...geometry});
        if (width === 390 && !route.includes('analysis')) {
          const summary = sidebar.locator(':scope > summary');
          if (await summary.count()) {
            await summary.click();
            await expect(sidebar).not.toHaveAttribute('open', '');
            await summary.click();
            await expect(sidebar).toHaveAttribute('open', '');
          } else {
            const toggle = page.locator('.nova-filter-toggle');
            await toggle.click(); await expect(sidebar).toBeHidden();
            await toggle.click(); await expect(sidebar).toBeVisible();
          }
        }
        if ([routes[0], routes[5], routes[8]].includes(route) && width !== 1024) {
          await page.screenshot({path:`${output}/sidebar-${engine}-${width}-${new URL(route, fixture.base_url).pathname.split('/').filter(Boolean).at(-1)}.png`});
        }
      }
    }
    step('Nine real list routes have right desktop filters, narrow single columns, native form ownership and usable collapse');
    await page.setViewportSize({width: 1440, height: 1000});
    await page.goto('/admin/catalog/product/?q=BROWSER');
    const toggle = page.locator('.nova-filter-toggle');
    await toggle.click(); await page.reload(); await expect(page.locator('#changelist-filter')).toBeHidden();
    await toggle.click();
    const facet = page.locator('#changelist-filter a[href*="_facets"]').first();
    await facet.click();
    assert.equal(new URL(page.url()).searchParams.get('q'), 'BROWSER');
    const status = page.locator('#changelist-filter a[href*="status__exact=active"]').first();
    await status.click();
    assert.equal(new URL(page.url()).searchParams.get('status__exact'), 'active');
    assert.equal(new URL(page.url()).searchParams.get('q'), 'BROWSER');
    await page.locator('#changelist-filter').getByRole('link', {name: /清除所有|Clear all/}).click();
    assert.equal(new URL(page.url()).searchParams.get('q'), 'BROWSER');
    assert.equal(new URL(page.url()).searchParams.has('status__exact'), false);
    step('Native facets, choices, clear links and path-based collapse memory retain search state');
    await page.goto('/admin/catalog/product/workspace/');
    await page.locator('.nova-workspace__filter-sidebar input[name=q]').fill('BROWSER');
    await page.locator('.nova-workspace__filter-sidebar button[type=submit]').click();
    await expect(page).toHaveURL(/q=BROWSER/);
    assert.ok(await page.locator('.nova-workspace__list-main tbody tr').count());
    await page.goto('/admin/operations/prices/');
    await page.locator('.nova-workspace__filter-sidebar input[name=q]').fill('');
    await page.locator('.nova-workspace__filter-sidebar button[type=submit]').click();
    assert.equal(new URL(page.url()).searchParams.has('sku'), false);
    await page.goto('/admin/catalog/product/workspace/checklist/');
    const formState = await page.evaluate(() => ({query:document.querySelector('input[name=q]').form.method,
      selection:document.querySelector('input[name=selected]').form.method,
      token:document.querySelector('form[data-nova-selection] input[name=csrfmiddlewaretoken]').form.method}));
    assert.deepEqual(formState, {query:'get',selection:'post',token:'post'});
    step('Actual GET submissions preserve results and reset stale selection; checklist POST selection and CSRF remain separate');
    await page.goto(routes[8]);
    const windowToken = await page.locator('#product-chart-filters input[name=chart_window]').inputValue();
    await page.locator('#product-chart-filters select[name=chart_status]').selectOption('draft');
    await page.locator('#product-chart-filters button[type=submit]').click();
    assert.equal(new URL(page.url()).searchParams.get('chart_status'), 'draft');
    assert.equal(new URL(page.url()).searchParams.get('chart_window'), windowToken);
    await page.locator('#product-tag-ranking > details > summary').click();
    const tagValues = await page.locator('#product-tag-ranking select[name=chart_tag] option').evaluateAll(nodes => nodes.slice(0, 2).map(x => x.value));
    assert.equal(tagValues.length, 2);
    await page.locator('#product-tag-ranking select[name=chart_tag]').selectOption(tagValues);
    await page.locator('#product-tag-ranking select[name=chart_tag_mode]').selectOption('at_least');
    await expect(page.locator('#product-tag-ranking input[name=chart_tag_min]')).toBeEnabled();
    await page.locator('#product-tag-ranking input[name=chart_tag_min]').fill('1');
    await page.locator('#product-tag-ranking button[type=submit]').click();
    const tagQuery = new URL(page.url()).searchParams;
    assert.deepEqual(tagQuery.getAll('chart_tag').sort(), tagValues.sort());
    assert.equal(tagQuery.get('chart_window'), windowToken);
    assert.equal(tagQuery.get('chart_status'), 'draft');
    assert.equal(tagQuery.get('chart_tag_min'), '1');
    await expect(page.locator('.nova-workspace__list-main #product-details')).toBeVisible();
    step('Both analysis GET forms actually submit signed state and repeated tags; tag rule controls remain functional');
    const nojs = await browser.newContext({baseURL:fixture.base_url,javaScriptEnabled:false,viewport:{width:1440,height:1000}});
    await nojs.addCookies(fixture.cookies.admin);
    const plain = await nojs.newPage();
    for (const route of [routes[0],routes[3],routes[8]]) {
      await plain.goto(route);
      await expect(plain.locator('#changelist-filter, .nova-workspace__filter-sidebar')).toBeVisible();
    }
    await nojs.close();
    step('Native links and details remain available with JavaScript disabled');
    assert.deepEqual(errors, []);
    report.passed=true;
    await context.close();
  } finally {
    await browser.close();
    writeFileSync(`${output}/sidebar-${engine}.json`, JSON.stringify(report,null,2)+'\n');
    if (appData) {
      try {rmSync(appData,{recursive:true,force:true});}
      catch(error) {if (!['EACCES','EPERM'].includes(error.code)) throw error; console.warn('Retained isolated Firefox test directory:',appData,error.code);}
    }
  }
}
