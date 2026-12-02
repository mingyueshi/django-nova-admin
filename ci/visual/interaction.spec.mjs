import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { palettes } from '../../dist/js/palette.js';

test('palette editor retains edits made while the preview is loading', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  await page.route('**/palette-preview.html', async route => {
    await pending;
    await route.continue();
  });
  await page.goto('/editor/palette-editor.html', { waitUntil: 'domcontentloaded' });
  const hex = page.getByRole('textbox', { name: '正文 HEX', exact: true });
  try {
    await page.locator('#full-export').check();
    await hex.fill('#123456');
    await expect(page.locator('#checks tr')).toHaveCount(0);
  } finally {
    release();
  }
  await expect(page.locator('#checks tr')).toHaveCount(10);
  await expect(hex).toHaveValue('#123456');
  await expect(page.frameLocator('#preview').locator('h1')).toHaveCSS('color', 'rgb(18, 52, 86)');
  await expect(page.locator('#css-code')).toHaveValue(/--body-fg: #123456;/);
  expect(errors).toEqual([]);
});

test('palette editor validates every preset and exports working scoped overrides', async ({
  page,
}) => {
  test.slow();
  const live = await page.context().newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/editor/palette-editor.html');
  const option = page.locator('#preset');
  await expect(option.locator('option')).toHaveCount(palettes.length);
  for (const [key] of palettes) {
    await option.selectOption(key);
    for (const mode of ['light', 'dark']) {
      await page.locator('[name=mode][value=' + mode + ']').check();
      await expect(page.locator('#checks tr')).toHaveCount(10);
      expect(await page.locator('#checks').innerText()).not.toContain('NaN');
      const editor = await page
        .locator('#colors input[type=color]')
        .evaluateAll((pickers) =>
          Object.fromEntries(
            pickers.map((picker) => [picker.id.slice('color'.length), picker.value]),
          ),
        );
      await live.goto('/case/' + key + '-standard-' + mode + '/login/');
      const actual = await live.locator('body').evaluate((element, roles) => {
        const style = getComputedStyle(element);
        return Object.fromEntries(
          roles.map((role) => [
            role,
            style
              .getPropertyValue(role)
              .trim()
              .toLowerCase()
              .replace(/^#(.)(.)(.)$/, '#$1$1$2$2$3$3'),
          ]),
        );
      }, Object.keys(editor));
      expect(editor, key + '/' + mode).toEqual(actual);
      await expect(page.locator('#settings-code')).toHaveValue(
        'NOVA_ADMIN_DEFAULT_PALETTE = "' + key + '"',
      );
    }
  }
  await page.locator('#full-export').check();
  await expect(page.locator('#css-code')).toHaveValue(/--button-hover-bg:/);
  await page.locator('#full-export').uncheck();
  await option.selectOption('teal');
  await page.locator('[value=light]').check();
  const body = page.getByRole('textbox', { name: '正文 HEX', exact: true });
  const panel = page.getByRole('textbox', { name: '面板 HEX' });
  await body.fill('invalid');
  await expect(body).toHaveAttribute('aria-invalid', 'true');
  await expect(page.locator('#copy')).toBeDisabled();
  await body.fill(await panel.inputValue());
  await expect(page.locator('#checks tr').first()).toContainText('1.00:1');
  await expect(page.locator('#checks tr').first()).toContainText('未通过');
  await body.fill('#123456');
  await expect(page.locator('#copy')).toBeEnabled();
  await expect(page.frameLocator('#preview').locator('h1')).toHaveCSS('color', 'rgb(18, 52, 86)');
  const css = await page.locator('#css-code').inputValue();
  for (const [profile, scheme, applies] of [
    ['teal-standard-light', 'dark', true],
    ['teal-standard-dark', 'light', false],
    ['standard-auto', 'light', true],
    ['standard-auto', 'dark', false],
    ['high-light', 'light', false],
  ]) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.goto('/case/' + profile + '/list/');
    expect(
      await page
        .locator('#nova-admin-palette option')
        .evaluateAll((options) => options.map((item) => item.value).sort()),
    ).toEqual(palettes.map(([name]) => name).sort());
    const before = await page.locator('body').evaluate((el) => getComputedStyle(el).color);
    await page.addStyleTag({ content: css });
    await expect(page.locator('body')).toHaveCSS('color', applies ? 'rgb(18, 52, 86)' : before);
  }
  expect(errors).toEqual([]);
});

async function contrast(locator, foreground = 'color') {
  return locator.evaluate((el, prop) => {
    const luminance = (color) => {
      const channels = color
        .match(/[\d.]+/g)
        .slice(0, 3)
        .map(Number)
        .map((v) => {
          const c = v / 255;
          return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
        });
      return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
    };
    // The measured admin controls have opaque solid backgrounds or transparent ancestors.
    let parent = el;
    while (parent && getComputedStyle(parent).backgroundColor === 'rgba(0, 0, 0, 0)')
      parent = parent.parentElement;
    const a = luminance(getComputedStyle(el)[prop]);
    const b = luminance(getComputedStyle(parent).backgroundColor);
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
  }, foreground);
}

test('high contrast in explicit and system modes, including forced colors', async ({ page }) => {
  for (const [mode, scheme] of [
    ['light', 'dark'],
    ['dark', 'light'],
    ['auto', 'light'],
    ['auto', 'dark'],
  ]) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.goto('/case/high-' + mode + '/login/');
    const expected =
      (mode === 'auto' ? scheme : mode) === 'dark' ? 'rgb(16, 16, 16)' : 'rgb(255, 255, 255)';
    await expect(page.locator('body')).toHaveCSS('background-color', expected);
    for (const selector of [
      '#login-form label[for=id_username]',
      '#id_username',
      '#login-form [type=submit]',
    ]) {
      expect(await contrast(page.locator(selector)), mode + ' ' + selector).toBeGreaterThanOrEqual(
        7,
      );
    }
    expect(await contrast(page.locator('#id_username'), 'borderTopColor')).toBeGreaterThanOrEqual(
      3,
    );
    await page.goto('/case/high-' + mode + '/form/');
    await page.locator('#id_name').fill('');
    await page.locator('input[name="_save"]').click();
    for (const [selector, minimum] of [
      ['.errornote', 7],
      ['.breadcrumbs a', 7],
      ['.submit-row a.deletelink', 7],
      ['#content h1', 4.5],
    ]) {
      expect(await contrast(page.locator(selector).first()), selector).toBeGreaterThanOrEqual(
        minimum,
      );
    }
  }
  await page.emulateMedia({ forcedColors: 'active' });
  const input = page.locator('#id_name');
  await input.focus();
  await expect(input).toHaveCSS('forced-color-adjust', 'auto');
  expect(await input.evaluate((el) => getComputedStyle(el).outlineStyle)).not.toBe('none');
  expect(await contrast(input)).toBeGreaterThanOrEqual(7);
});

async function openListColumns(page) {
  const options = page.locator('.nova-list-options > summary');
  const columns = page.locator('.nova-list-options .nova-columns');
  await options.click();
  await columns.locator(':scope > summary').click();
  return { options, columns };
}

test('RTL long labels, keyboard dialog, sticky columns, resize, scrolling and Django sorting', async ({
  page,
}) => {
  await page.goto('/case/rtl/list/');
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.locator('script[data-all]')).toHaveAttribute('data-all', '4 عناصر محددة');
  const search = page.locator('[data-nova-command-open]');
  await search.focus();
  await page.keyboard.press('Control+k');
  await expect(page.locator('#nova-command-query')).toBeFocused();
  await expect(page.locator('#nova-command-help')).toContainText('مفاتيح الأسهم');
  await page.keyboard.press('ArrowDown');
  await expect(page.locator('#nova-command-results a:focus')).toHaveCount(1);
  await page.keyboard.press('Escape');
  await expect(search).toBeFocused();
  const header = page.locator('th.column-sku');
  await expect(page.locator('#result_list')).toHaveClass(/nova-product-identity/);
  const { options, columns } = await openListColumns(page);
  // Moving SKU out of the default product identity gives it an independent column.
  const sku = columns.locator('li').filter({ has: page.locator('input[name=order][value=sku]') });
  await sku.locator('button[data-move="1"]').click();
  await columns.locator('button[value=save]').click();
  await expect(header).toBeVisible();
  await options.click();
  const grip = header.getByRole('separator');
  await grip.focus();
  await expect(grip).toHaveAttribute('aria-description', /مفاتيح الأسهم/);
  const before = Number(await grip.getAttribute('aria-valuenow'));
  await grip.press('ArrowLeft');
  expect(Number(await grip.getAttribute('aria-valuenow'))).toBeGreaterThan(before);
  const widened = Number(await grip.getAttribute('aria-valuenow'));
  await grip.scrollIntoViewIfNeeded();
  const rect = await grip.boundingBox();
  const x = rect.x + rect.width / 2,
    y = rect.y + rect.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x - 24, y);
  await page.mouse.up();
  expect(Number(await grip.getAttribute('aria-valuenow'))).toBeGreaterThan(widened);
  const pin = page.locator('tbody .nova-pinned').first();
  await expect(pin).toHaveCSS('position', 'sticky');
  await expect(pin).toHaveCSS('right', '0px');
  await expect(page.locator('td.field-sku').first()).toHaveCSS('unicode-bidi', 'plaintext');
  await expect(page.locator('.nova-results-scrollbar')).toHaveAttribute('dir', 'rtl');
  await page.locator('.nova-results-scrollbar').press('End');
  expect(await page.locator('.results').evaluate((el) => el.scrollLeft)).toBeLessThan(0);
  const sort = header.locator('a[href*="o="]').first();
  await sort.click();
  await expect(page).toHaveURL(/[?&]o=/);
  await expect(header).toHaveClass(/sorted/);
  await page.locator('.nova-appearance > summary').click();
  const contrast = page.locator('#nova-admin-contrast + .nova-choice-control').getByRole('combobox');
  await contrast.press('Enter');
  await expect(page.locator('.nova-appearance').getByRole('listbox')).toBeVisible();
  await contrast.press('Escape');
  await expect(page.locator('.nova-appearance')).toHaveAttribute('open', '');
  await contrast.press('Enter');
  await contrast.press('ArrowDown');
  await contrast.press('Enter');
  await expect(page.locator('#nova-admin-contrast')).toHaveValue('high');
  await page.locator('.nova-theme-switcher button').click();
  await expect(page.locator('body')).toHaveClass(/nova-contrast-high/);
  await expect(page).toHaveURL(/[?&]o=/);
});

for (const { profile, viewport } of [
  { profile: 'default-compact-dark', viewport: { width: 1280, height: 800 } },
  { profile: 'rtl', viewport: { width: 320, height: 740 } },
]) {
  test.describe(profile, () => {
    test.use({ viewport });
    test('sidebar add links stay centered with host styles', async ({ page }) => {
      const mobile = profile === 'rtl';
      await page.goto('/case/' + profile + '/list/');
      if (mobile) await page.locator('#nova-mobile-nav-toggle').click();
      const section = page.locator('[data-nova-nav-section="business"]');
      if ((await section.getAttribute('open')) === null)
        await section.locator(':scope > summary').click();
      const app = section.locator('[data-nova-nav-app="catalog"]');
      if ((await app.getAttribute('open')) === null) await app.locator(':scope > summary').click();

      await page.addStyleTag({
        content: 'th, td { vertical-align: top; line-height: 1.75; } td a { padding: 2px 6px; }',
      });
      const row = app.locator('[data-nova-nav-model="product"]');
      const label = row.locator('.nova-nav-model-label');
      const add = row.locator('.nova-nav-add');
      if (mobile) {
        await label.evaluate((element) => {
          element.textContent = 'اسمطويلSKU'.repeat(10);
        });
      }

      await expect(add).toBeVisible();
      const labelBox = await label.boundingBox();
      const addBox = await add.boundingBox();
      const center = ({ y, height }) => y + height / 2;
      expect(Math.abs(center(labelBox) - center(addBox)), profile).toBeLessThanOrEqual(1);
      const otherAddBox = await app.locator('[data-nova-nav-model="tag"] .nova-nav-add').boundingBox();
      expect(addBox.x, profile).toBeCloseTo(otherAddBox.x, 0);
      if (mobile) {
        expect(labelBox.height).toBeGreaterThan(30);
        expect(addBox.x + addBox.width).toBeLessThanOrEqual(labelBox.x);
        expect(addBox.width).toBeGreaterThanOrEqual(44);
        expect(addBox.height).toBeGreaterThanOrEqual(44);
      } else {
        expect(labelBox.x + labelBox.width).toBeLessThanOrEqual(addBox.x);
        await expect(add).toHaveAccessibleName(/.+/);
        await add.press('Enter');
        await expect(page).toHaveURL(/\/admin\/catalog\/product\/add\/$/);
      }
    });
  });
}

for (const [kind, selector] of [
  ['site', '#branding .nova-brand-name'],
  ['section', '[data-nova-nav-section="business"] > summary .nova-nav-label'],
  ['model', '[data-nova-nav-model="product"] .nova-nav-model-label'],
]) {
  test('desktop sidebar adapts to a long ' + kind + ' name', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/case/locale-zh-hans/list/');
    const nav = page.locator('#nav-sidebar');
    const label = page.locator(selector);
    const originalWidth = (await nav.boundingBox()).width;
    const name = '各区域供应商合同变更与商品库存联合审核记录'.repeat(kind === 'model' ? 8 : 2);
    // Render a host-sized name before the theme's deferred scripts initialize.
    await page.addInitScript(({ selector, name }) => {
      document.addEventListener('readystatechange', () => {
        if (document.readyState === 'interactive') document.querySelector(selector).textContent = name;
      }, { once: true });
    }, { selector, name });
    await page.reload();
    await expect(label).toHaveText(name);
    await expect.poll(async () => (await nav.boundingBox()).width).toBeGreaterThan(originalWidth);
    const lines = await label.evaluate(element => {
      const text = document.createRange();
      text.selectNodeContents(element);
      return new Set([...text.getClientRects()].map(rect => rect.top)).size;
    });
    expect(lines).toBe(1);
    if (await label.evaluate(element => element.scrollWidth > element.clientWidth)) {
      await expect(label).toHaveAttribute('title', name);
    }
    const navBox = await nav.boundingBox();
    expect(navBox.width).toBeLessThan((await page.locator('#content').boundingBox()).width);
    const model = nav.locator('[data-nova-nav-model="product"]');
    const add = model.locator('.nova-nav-add');
    const nameBox = await model.locator('.nova-nav-model-label').boundingBox();
    const addBox = await add.boundingBox();
    expect(nameBox.x + nameBox.width).toBeLessThanOrEqual(addBox.x + 1);
    expect(addBox.x + addBox.width).toBeLessThanOrEqual(navBox.x + navBox.width);
    await expect(add).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1440);
  });
}

test('empty and filtered-out changelists fit their visible contents', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/list/');
  await page.goto('/admin/auth/group/');
  const form = page.locator('#changelist-form');
  await expect(form.locator('.nova-workbench-empty')).toBeVisible();
  await expect(form.locator('.nova-workbench-empty a')).toHaveCount(0);
  for (const model of ['memberprofile', 'product']) {
    await page.goto('/admin/catalog/' + model + '/?q=__no_such_record__');
    const toggle = page.locator('.nova-filter-toggle');
    if (await toggle.getAttribute('aria-expanded') === 'true') await toggle.click();
    await expect(page.locator('#changelist-filter')).toBeHidden();
    const empty = form.locator('.nova-workbench-empty');
    await expect(empty.getByRole('link')).toBeVisible();
    await expect(form.locator('#result_list, .actions')).toHaveCount(0);
    const listBox = await page.locator('#changelist').boundingBox();
    const formBox = await form.boundingBox();
    expect(listBox.y + listBox.height - formBox.y - formBox.height).toBeLessThan(12);
    await empty.getByRole('link').click();
    await expect(form.locator('#result_list')).toBeVisible();
  }
});

test('mobile RTL navigation, long labels, messages, and login forms fit the viewport', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/case/rtl/messages/');
  const nav = page.locator('#nova-mobile-nav-toggle');
  await nav.click();
  await expect(nav).toHaveAttribute('aria-expanded', 'true');
  await page.keyboard.press('Escape');
  await expect(nav).toBeFocused();
  await expect(nav).toHaveAttribute('aria-expanded', 'false');
  await page.locator('[data-nova-message-toggle]').click();
  await expect(page.locator('[data-nova-message-list]')).toBeHidden();
  const summary = page.locator('.nova-appearance > summary');
  await expect(summary).toContainText('تخصيص المظهر');
  await summary.click();
  await expect(page.locator('#nova-admin-contrast + .nova-choice-control').getByRole('combobox')).toBeVisible();
  for (const route of [
    '',
    '/case/rtl/login/',
    '/case/rtl/form/',
    '/case/rtl/delete/',
    '/case/rtl/dashboard/',
  ]) {
    if (route) await page.goto(route);
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
      route,
    ).toBeLessThanOrEqual(390);
  }
});

const locales = JSON.parse(
  readFileSync(new URL('../../django-theme/tests/locales.json', import.meta.url)),
);
test('dashboard header controls and dropdowns share a style across widths', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/dashboard/');
  const header = page.locator('#header .nova-user-tools');
  const controls = header.locator('.nova-header-control');
  const appearance = header.locator('.nova-appearance');
  const account = header.locator('.nova-account');
  const summary = account.locator('summary');
  const panelStyle = panel => panel.evaluate(element => {
    const { backgroundColor, border, borderRadius, boxShadow } = getComputedStyle(element);
    return { backgroundColor, border, borderRadius, boxShadow };
  });
  await expect(controls).toHaveCount(4);
  await expect(controls.locator('svg[aria-hidden="true"]')).toHaveCount(4);

  for (const width of [1280, 768, 320]) {
    await page.setViewportSize({ width, height: 800 });
    const styles = await controls.evaluateAll(elements => elements.map(element => {
      const { height } = element.getBoundingClientRect();
      const { backgroundColor, border, borderRadius, color, font } = getComputedStyle(element);
      return { height: Math.round(height), backgroundColor, border, borderRadius, color, font };
    }));
    expect(styles).toEqual(Array(4).fill(styles[0]));
    expect(styles[0].height).toBeGreaterThanOrEqual(width === 320 ? 44 : 36);
    expect(await page.locator('#header').evaluate(element => element.scrollWidth)).toBeLessThanOrEqual(width);
  }

  await appearance.locator('summary').press('Enter');
  const appearancePanel = appearance.locator('.nova-menu__panel');
  await expect(appearancePanel).toBeVisible();
  const style = await panelStyle(appearancePanel);
  await summary.press('Enter');
  await expect(appearancePanel).toBeHidden();
  const accountPanel = account.locator('.nova-menu__panel');
  await expect(accountPanel.locator('#logout-form button')).toBeVisible();
  expect(await panelStyle(accountPanel)).toEqual(style);
  const box = await accountPanel.boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(320);
  await summary.press('Escape');
  await expect(accountPanel).toBeHidden();
  await expect(summary).toBeFocused();
});

for (const locale of locales) {
  test('localized controls and keyboard instructions: ' + locale.code, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 740 });
    await page.goto('/case/locale-' + locale.code + '/list/');
    await expect(page.locator('html')).toHaveAttribute('dir', locale.dir);
    const summary = page.locator('.nova-appearance > summary');
    await expect(summary).toContainText(locale.appearance);
    // Exercise expansion without shipping artificial copy in a locale.
    await summary.locator('.nova-header-label').evaluate((label) => {
      label.textContent = label.textContent.repeat(3);
    });
    expect(
      await summary.evaluate((element) => element.scrollWidth - element.clientWidth),
    ).toBeLessThanOrEqual(1);
    await summary.click();
    const box = await page.locator('.nova-appearance-panel').boundingBox();
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(320);
    await summary.click();
    await expect(page.locator('.nova-column-grip').first()).toHaveAttribute(
      'aria-description',
      new RegExp(locale.resize),
    );
    await page.locator('[data-nova-command-open]').click();
    await expect(page.locator('#nova-command-help')).toContainText(locale.keyboard);
    await page.keyboard.press('Escape');
    await expect(page.locator('[data-nova-command-open]')).toBeFocused();
  });
}

test('RTL actions, column preferences, pagination, print sheet and charts', async ({ page }) => {
  await page.goto('/case/rtl/list/');
  await page.locator('.action-select').first().check();
  await expect(page.locator('.action-select:checked')).toHaveCount(1);
  const productCode = page.locator('#result_list .field-name small').first();
  await expect(productCode).toBeVisible();
  const { options, columns } = await openListColumns(page);
  const sku = columns.locator('[name=visible][value=sku]');
  await sku.uncheck();
  await columns.locator('button[value=save]').click();
  const skuHeader = page.locator('#result_list th.column-sku');
  await expect(skuHeader).toHaveAttribute('data-nova-column-hidden', '');
  await expect(skuHeader).toBeHidden();
  await expect(productCode).toBeHidden();
  await options.click();
  const sizes = page.locator('#nova-page-size');
  const other = await sizes.locator('option:not(:checked)').first().getAttribute('value');
  await page.locator('#nova-page-size + .nova-choice-control').getByRole('combobox').click();
  await page.getByRole('option', { name: other, exact: true }).click();
  await page.locator('button[form=nova-page-size-form]').click();
  await page.waitForURL((url) => url.searchParams.get('_nova_page_size') === other);
  await expect(skuHeader).toHaveAttribute('data-nova-column-hidden', '');
  await options.click();
  await expect(page.locator('.nova-list-options [data-nova-print]')).toBeVisible();
  await page.evaluate(() => {
    window.addEventListener(
      'beforeprint',
      () => {
        const table = document.querySelector('.nova-print-sheet table');
        window.novaPrintedTable = table && {
          rows: table.rows.length,
          direction: getComputedStyle(table).direction,
        };
      },
      { once: true },
    );
  });
  await page.pdf();
  const printed = await page.evaluate(() => window.novaPrintedTable);
  expect(printed?.direction).toBe('rtl');
  expect(printed.rows).toBeGreaterThan(1);
  await page.goto('/case/rtl/dashboard/');
  await expect(page.locator('.nova-kpis dt').first()).toBeVisible();
  const statusChart = page.locator('.nova-category-chart');
  await expect(statusChart.locator('canvas')).toBeVisible();
  await expect(statusChart.locator('tbody tr').first()).toBeHidden();
  await statusChart.locator('summary').press('Enter');
  await expect(statusChart.locator('tbody tr').first()).toBeVisible();
  await expect(page.locator('.nova-daily-chart time').first()).toBeVisible();
});

test('notifications keep the read action aligned and update the unread count', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/notifications/');
  const inbox = page.getByRole('region', { name: '我的通知' });
  const unread = inbox.locator('.nova-inbox-row--unread');
  const button = unread.getByRole('button', { name: '标记已读' });
  await expect(inbox.getByRole('status')).toHaveText('未读通知 1 条');
  await expect(inbox.getByRole('listitem')).toHaveCount(25);
  await expect(unread.getByText('上架审批已通过')).toBeVisible();
  await expect(button).toHaveAccessibleDescription(await unread.locator('.nova-inbox-title').innerText());
  await expect(unread.locator('.nova-inbox-title')).toHaveAttribute('href', /product\/\d+\/change\/$/);
  const pagination = inbox.getByRole('navigation', { name: '通知分页' });
  await pagination.getByRole('link', { name: '下一页' }).click();
  await expect(inbox.getByRole('listitem')).toHaveCount(1);
  await expect(inbox.getByText('上架审批已驳回')).toBeVisible();
  await pagination.getByRole('link', { name: '上一页' }).click();
  await page.setViewportSize({ width: 320, height: 800 });
  const row = await unread.boundingBox();
  const action = await button.boundingBox();
  const badges = await inbox.locator('.nova-inbox-status').evaluateAll(elements =>
    elements.map(element => element.getBoundingClientRect().x),
  );
  expect(new Set(badges).size).toBe(1);
  expect(action.x + action.width).toBeLessThanOrEqual(row.x + row.width);
  expect(row.x + row.width).toBeLessThanOrEqual(320);
  await button.click();
  await expect(inbox.getByRole('status')).toHaveText('未读通知 0 条');
  await expect(unread).toHaveCount(0);
  await expect(inbox.getByText('已读', { exact: true })).toHaveCount(25);
});

test('the category navigation opens the tree with access to the searchable list', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/list/');
  await page.locator('#nav-sidebar [data-nova-nav-model="category"] th a').click();
  await expect(page).toHaveURL(/\/admin\/catalog\/category\/tree\/$/);
  await page.setViewportSize({ width: 390, height: 800 });
  await expect(page.getByRole('heading', { name: '商品分类树' })).toBeVisible();
  await expect(page.locator('.object-tools').getByRole('link', { name: '新增分类' })).toBeVisible();
  await page.locator('.object-tools').getByRole('link', { name: '分类列表' }).click();
  await expect(page.locator('#result_list')).toBeVisible();
  const search = page.locator('#searchbar');
  await search.fill('设计');
  await search.press('Enter');
  await expect(page).toHaveURL(url => url.searchParams.get('q') === '设计' && url.searchParams.get('view') === 'list');
  await expect(page.locator('#result_list')).toContainText('设计工作室');
});

test('category tree names, sibling order and parent changes can be saved on the tree', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/category-tree/');
  const first = page.locator('#category-5002 > .category-inline-row');
  const second = page.locator('#category-5003 > .category-inline-row');
  const nested = page.locator('#category-5004');
  const branch = page.locator('#category-5002');
  const preview = page.locator('.category-drag-preview');
  const hoverList = branch.locator(':scope > details > ul');
  const grip = second.getByRole('button', { name: '拖动排序「分类乙」' });
  const name = first.locator('[data-tree-name]');
  const editor = first.getByRole('textbox', { name: '分类名称' });

  async function dropAtEdge(handle, target, action) {
    await handle.scrollIntoViewIfNeeded();
    await target.locator(':scope > .category-inline-row').scrollIntoViewIfNeeded();
    const from = await handle.boundingBox();
    const to = await target.locator(':scope > .category-inline-row').boundingBox();
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
    await page.mouse.down();
    const offset = action === 'before' ? 6 : to.height - 6;
    await page.mouse.move(to.x + to.width / 2, to.y + offset, { steps: 8 });
    await expect(target).toHaveAttribute('data-tree-drop', action);
    await page.mouse.up();
  }

  async function expectDropCue(target, label, destination) {
    const marker = target.locator(':scope > .category-inline-row > .category-drop-label');
    await expect(marker).toBeVisible();
    await expect(marker).toHaveText(label);
    await expect(preview.locator('.category-drag-intent .category-drop-badge')).toHaveText(label);
    await expect(preview.locator('.category-drag-intent > span:last-child')).toHaveText(destination);
  }

  async function measureBranchTransition(movePointer) {
    await hoverList.evaluate(list => {
      const animate = list.animate;
      list.animate = function (...args) {
        delete this.animate;
        const animation = animate.apply(this, args);
        animation.pause();
        return animation;
      };
    });
    await movePointer();
    return hoverList.evaluate(async list => {
      const deadline = performance.now() + 2500;
      let animation;
      while (!(animation = list.getAnimations().find(item => item.playState !== 'finished')) && performance.now() < deadline) {
        await new Promise(requestAnimationFrame);
      }
      if (!animation) return null;
      animation.pause();
      const { effect } = animation;
      const heights = effect.getKeyframes().map(frame => parseFloat(frame.height));
      animation.currentTime = effect.getTiming().duration / 2;
      const middle = list.getBoundingClientRect().height;
      const inert = list.inert;
      animation.finish();
      return { from: heights[0], to: heights[1], middle, inert };
    });
  }

  await expect(nested).toBeHidden();
  await name.click();
  await expect(editor).toBeFocused();
  await editor.fill('不保存');
  await editor.press('Escape');
  await expect(name).toHaveText('分类甲');
  await name.click();
  await editor.fill('新分类甲');
  await editor.press('Enter');
  await expect(name).toHaveText('新分类甲');
  await expect(nested).toBeHidden();
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await grip.scrollIntoViewIfNeeded();
  const held = await grip.boundingBox();
  const collapsed = await first.boundingBox();
  await page.mouse.move(held.x + held.width / 2, held.y + held.height / 2);
  await page.mouse.down();
  const opening = await measureBranchTransition(() =>
    page.mouse.move(collapsed.x + 50, collapsed.y + collapsed.height / 2, { steps: 8 }),
  );
  expect(opening).not.toBeNull();
  expect(opening.from).toBe(0);
  expect(opening.middle).toBeGreaterThan(opening.from);
  expect(opening.middle).toBeLessThan(opening.to);
  expect(opening.inert).toBe(false);
  await expect(branch).toHaveAttribute('data-tree-drop', 'inside');
  await expect(nested).toBeVisible();
  const originalBranch = page.locator('#category-5001 > details');
  const hint = await page.locator('.category-tree-hint').boundingBox();
  const closing = await measureBranchTransition(() =>
    page.mouse.move(hint.x + 30, hint.y + hint.height / 2),
  );
  expect(closing).not.toBeNull();
  expect(closing.to).toBe(0);
  expect(closing.middle).toBeGreaterThan(closing.to);
  expect(closing.middle).toBeLessThan(closing.from);
  expect(closing.inert).toBe(true);
  await expect(nested).toBeHidden();
  await expect(originalBranch).toHaveAttribute('open', '');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const closedRow = await first.boundingBox();
  await page.mouse.move(closedRow.x + 50, closedRow.y + closedRow.height / 2, { steps: 8 });
  await expect(nested).toBeVisible();
  expect(await hoverList.evaluate(list => list.getAnimations().length)).toBe(0);
  const childRow = await nested.locator(':scope > .category-inline-row').boundingBox();
  await page.mouse.move(childRow.x + 50, childRow.y + childRow.height / 2, { steps: 8 });
  await expect(nested).toHaveAttribute('data-tree-drop', 'inside');
  await page.mouse.up();
  await expect(nested.locator(':scope > details > ul > #category-5003')).toBeVisible();
  await expect(branch.locator(':scope > details')).toHaveAttribute('open', '');
  await dropAtEdge(grip, branch, 'after');
  await expect(page.locator('#category-5001 > details > ul > #category-5003')).toBeVisible();

  await grip.scrollIntoViewIfNeeded();
  const start = await grip.boundingBox();
  const target = await first.boundingBox();
  await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
  await page.mouse.down();
  await page.mouse.move(target.x + 40, target.y + target.height - 6, { steps: 8 });
  await expect(preview).toHaveText('分类乙', { useInnerText: true });
  expect(await branch.getAttribute('data-tree-drop')).toBeNull();
  await page.mouse.move(target.x + 40, target.y + 8, { steps: 8 });
  await expect(branch).toHaveAttribute('data-tree-drop', 'before');
  await expectDropCue(branch, '前面', '新分类甲');
  await page.mouse.up();
  await expect(preview).toHaveCount(0);
  await expect(page.locator('.category-drop-label')).toHaveCount(0);
  const order = page.locator('#category-5001 > details > ul > li > .category-inline-row > [data-tree-name]');
  await expect(order).toHaveText(['分类乙', '新分类甲']);
  await page.reload();
  await expect(order).toHaveText(['分类乙', '新分类甲']);
  await expect(nested).toBeHidden();
  await first.getByRole('button', { name: '展开「新分类甲」' }).click();
  await expect(nested).toBeVisible();
  const reorderedHandle = await grip.boundingBox();
  const expandedRow = await first.boundingBox();
  await page.mouse.move(reorderedHandle.x + reorderedHandle.width / 2, reorderedHandle.y + reorderedHandle.height / 2);
  await page.mouse.down();
  await page.mouse.move(expandedRow.x + 40, expandedRow.y + expandedRow.height - 6, { steps: 8 });
  await expect(branch).toHaveAttribute('data-tree-drop', 'after');
  await expectDropCue(branch, '后面', '新分类甲');
  await page.mouse.up();
  await expect(order).toHaveText(['新分类甲', '分类乙']);
  await expect(nested).toBeVisible();
  await grip.press('ArrowUp');
  await expect(order).toHaveText(['分类乙', '新分类甲']);

  const leaf = page.locator('#category-5003');
  const sourceRow = await first.boundingBox();
  const leafRow = await second.boundingBox();
  await page.mouse.move(sourceRow.x + sourceRow.width / 2, sourceRow.y + sourceRow.height / 2);
  await page.mouse.down();
  await page.mouse.move(leafRow.x + leafRow.width / 2, leafRow.y + leafRow.height / 2, { steps: 8 });
  await expect(leaf).toHaveAttribute('data-tree-drop', 'inside');
  await expectDropCue(leaf, '子分类', '分类乙');
  await page.mouse.up();
  await expect(leaf.locator(':scope > details > ul > #category-5002')).toBeVisible();
  await expect(nested).toBeVisible();
  await expect(order).toHaveText(['分类乙']);
  await expect(second.getByRole('button', { name: '收起「分类乙」' })).toBeVisible();

  const parentGrip = await grip.boundingBox();
  const illegalTarget = await first.boundingBox();
  await page.mouse.move(parentGrip.x + parentGrip.width / 2, parentGrip.y + parentGrip.height / 2);
  await page.mouse.down();
  await page.mouse.move(illegalTarget.x + 50, illegalTarget.y + illegalTarget.height / 2, { steps: 8 });
  await expect(preview).toHaveText('分类乙', { useInnerText: true });
  await expect(branch).not.toHaveAttribute('data-tree-drop');
  await page.mouse.up();
  await expect(order).toHaveText(['分类乙']);

  await page.reload();
  await second.getByRole('button', { name: '展开「分类乙」' }).click();
  await expect(leaf.locator(':scope > details > ul > #category-5002')).toBeVisible();

  const root = page.locator('#category-5001');
  const topLevel = page.locator('.category-tree > li > .category-inline-row > [data-tree-name]');
  await dropAtEdge(first.getByRole('button', { name: '拖动排序「新分类甲」' }), root, 'before');
  await expect(topLevel).toHaveText(['设计工作室', '新分类甲', '排序演示']);
  await expect(second.locator('[data-tree-toggle]')).toBeHidden();
  await page.reload();
  await expect(topLevel).toHaveText(['设计工作室', '新分类甲', '排序演示']);
  await expect(nested).toBeVisible();
  await dropAtEdge(grip, nested, 'after');
  const children = branch.locator(':scope > details > ul > li > .category-inline-row > [data-tree-name]');
  await expect(children).toHaveText(['子分类', '分类乙']);
  await expect(root.locator(':scope > .category-inline-row > [data-tree-toggle]')).toBeHidden();
  await page.reload();
  await expect(children).toHaveText(['子分类', '分类乙']);
  await expect(page).toHaveURL(/\/admin\/catalog\/category\/tree\/$/);

  const notice = page.locator('[data-tree-notice]');
  const undo = notice.getByRole('button', { name: '撤销' });
  await page.clock.install();
  await dropAtEdge(grip, nested, 'before');
  await expect(undo).toBeVisible();
  await page.clock.fastForward(4000);
  await grip.press('ArrowDown');
  await expect(children).toHaveText(['子分类', '分类乙']);
  await page.clock.fastForward(3000);
  await expect(undo).toBeVisible();
  await undo.hover();
  await page.clock.fastForward(6500);
  await expect(undo).toBeVisible();
  await undo.focus();
  await page.mouse.move(0, 0);
  await page.clock.fastForward(6500);
  await expect(undo).toBeFocused();
  await undo.press('Enter');
  await expect(children).toHaveText(['分类乙', '子分类']);
  await expect(notice).toContainText('已撤销移动');
  await page.clock.fastForward(6500);
  await expect(notice).toBeHidden();

  await dropAtEdge(grip, nested, 'after');
  await expect(undo).toBeVisible();
  await page.clock.fastForward(6500);
  await expect(notice).toBeHidden();
  await expect(children).toHaveText(['子分类', '分类乙']);
});

test('category drag scrolls at a distance-based speed without moving the pointer', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/category-tree/');
  await page.addStyleTag({ content: '.category-tree { padding-bottom: 800px } #category-5001 { margin-top: 1250px }' });
  const grip = page.locator('#category-101 > .category-inline-row > [data-tree-grip]');
  const target = page.locator('#category-5001 > .category-inline-row');
  await grip.scrollIntoViewIfNeeded();
  const { height } = page.viewportSize();
  const from = await grip.boundingBox();
  expect((await target.boundingBox()).y).toBeGreaterThan(height);
  const scrollY = () => page.evaluate(() => window.scrollY);
  const time = new Date('2026-12-01T00:00:00Z');
  await page.clock.install({ time });
  await page.clock.pauseAt(new Date(time.getTime() + 10_000));

  const x = from.x + from.width / 2;
  await page.mouse.move(x, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(x, height - 55);
  await page.clock.runFor(400);
  const slowStart = await scrollY();
  await page.clock.runFor(500);
  const slow = await scrollY() - slowStart;
  expect(slow).toBeGreaterThan(20);

  await page.mouse.move(x, height - 5);
  await page.clock.runFor(400);
  const fastStart = await scrollY();
  await page.clock.runFor(500);
  expect(await scrollY() - fastStart).toBeGreaterThan(slow * 2);
  await page.clock.runFor(650);
  const visible = await target.boundingBox();
  expect(visible.y).toBeGreaterThan(80);
  expect(visible.y + visible.height).toBeLessThan(height - 80);
  await page.mouse.move(visible.x + visible.width / 2, visible.y + visible.height / 2);
  await page.clock.runFor(32);
  await expect(page.locator('#category-5001')).toHaveAttribute('data-tree-drop', 'inside');
  await expect(target.locator('.category-drop-label')).toHaveText('子分类');
  await expect(page.locator('.category-drag-intent > span:last-child')).toHaveText('排序演示');
  const stopped = await scrollY();
  await page.clock.runFor(200);
  expect(await scrollY()).toBe(stopped);

  await page.mouse.move(x, 5);
  await page.clock.runFor(400);
  expect(await scrollY()).toBeLessThan(stopped - 100);
  await page.keyboard.press('Escape');
  await page.mouse.up();
  const released = await scrollY();
  await page.clock.runFor(300);
  expect(await scrollY()).toBe(released);
});

test('navigation and featured switches animate with motion enabled', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/case/locale-zh-hans/list/');
  const section = page.locator('#nav-sidebar [data-nova-nav-section="business"]');
  const animateSection = opening => section.evaluate((element, opening) => {
    const height = element.getBoundingClientRect().height;
    element.querySelector('summary').click();
    const animation = element.getAnimations()[0];
    if (!animation) return false;
    animation.pause();
    animation.currentTime = 100;
    const middle = element.getBoundingClientRect().height;
    animation.finish();
    if (opening) return middle > height;
    return middle < height && middle > element.querySelector('summary').offsetHeight;
  }, opening);
  expect(await animateSection(false)).toBe(true);
  await expect(section).not.toHaveAttribute('open', '');
  expect(await animateSection(true)).toBe(true);
  await expect(section).toHaveAttribute('open', '');
  const rail = await page.locator('#container').evaluate(element => {
    const railWidth = () => parseFloat(getComputedStyle(element).gridTemplateColumns);
    const open = railWidth();
    element.querySelector('#toggle-nav-sidebar').click();
    const animation = element.getAnimations().find(item => item.transitionProperty === 'grid-template-columns');
    if (!animation) return null;
    animation.pause();
    animation.currentTime = 110;
    const middle = railWidth();
    animation.finish();
    return { open, middle, closed: railWidth() };
  });
  expect(rail.middle).toBeLessThan(rail.open);
  expect(rail.middle).toBeGreaterThan(rail.closed);
  await expect(page.locator('#toggle-nav-sidebar')).toHaveAttribute('aria-expanded', 'false');
  const featured = page.locator('input.nova-switch').first();
  expect(await featured.evaluate(element => {
    element.click();
    return element.getAnimations().some(animation => animation.transitionProperty?.startsWith('background-position'));
  })).toBe(true);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(featured).toHaveCSS('transition-duration', '0s');
});

test('operations menus keep separate disclosure choices and support group and model searches', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/list/');
  const ops = page.locator('[data-nova-nav-section="operations"]');
  const orders = ops.locator('[data-nova-nav-app="operations/orders"]');
  const reports = ops.locator('[data-nova-nav-app="operations/reports"]');
  await ops.locator(':scope > summary').click();
  await orders.locator('summary').press('Enter');
  await expect(orders.getByRole('link', { name: '商城订单', exact: true })).toBeVisible();
  const filter = page.locator('#nav-filter');
  await filter.fill('经营报表');
  await expect(orders).toBeHidden();
  await expect(reports.getByRole('link', { name: '经营日报与月报', exact: true })).toBeVisible();
  await filter.fill('支付回执');
  await expect(ops.locator('tbody tr:visible')).toHaveCount(1);
  await filter.fill('');
  await expect(orders).toHaveAttribute('open', '');
  await expect(reports).not.toHaveAttribute('open', '');
  await page.reload();
  await expect(orders).toHaveAttribute('open', '');
  await expect(reports).not.toHaveAttribute('open', '');

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/admin/');
  const homeCard = page.locator('#content-main > .app-operations');
  await homeCard.locator(':scope > summary').click();
  const homeReports = homeCard.locator('details').filter({ hasText: '经营报表' });
  await homeReports.locator('summary').click();
  await expect(homeReports.getByRole('link', { name: '经营日报与月报', exact: true })).toBeVisible();
  await homeCard.getByRole('link', { name: '查看应用' }).click();
  const reportCard = page.locator('#content-main details').filter({ hasText: '经营报表' });
  await reportCard.locator('summary').click();
  await reportCard.getByRole('link', { name: '经营日报与月报', exact: true }).click();
  await expect(page).toHaveURL(/\/operations\/businessreport\/$/);
  await page.locator('#nova-mobile-nav-toggle').click();
  await expect(reports.locator('a[aria-current="page"]')).toBeVisible();
});

test('collapsed desktop navigation exposes the same links on hover and keyboard', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/list/');
  const nav = page.locator('#nav-sidebar');
  const toggle = page.locator('#toggle-nav-sidebar');
  const business = nav.locator(':scope > [data-nova-nav-section="business"]');
  const system = nav.locator(':scope > [data-nova-nav-section="system"]');
  const businessIcon = business.locator(':scope > summary');
  const systemIcon = system.locator(':scope > summary');
  const product = business.locator('.nova-nav-group th a[href="/admin/catalog/product/"]');
  const groups = system.locator('.nova-nav-group th a[href="/admin/auth/group/"]');
  const filter = nav.locator('#nav-filter');
  const home = nav.getByRole('link', { name: '工作台', exact: true });
  await home.focus();
  await page.keyboard.press('Tab');
  await expect(toggle).toBeFocused();
  const homeBox = await home.boundingBox();
  const toggleBox = await toggle.boundingBox();
  expect(toggleBox.x).toBeGreaterThan(homeBox.x + homeBox.width);
  expect(Math.abs(toggleBox.y + toggleBox.height / 2 - homeBox.y - homeBox.height / 2)).toBeLessThanOrEqual(1);
  await expect(businessIcon.locator('svg')).toBeVisible();
  await filter.fill('无匹配');
  await toggle.press('Enter');
  await expect(nav).toHaveAttribute('data-nova-nav-rail', '');
  await expect(toggle).toBeFocused();
  await expect(filter).toBeHidden();
  await expect(product).toBeHidden();
  await businessIcon.hover();
  await expect(product).toBeVisible();
  await product.hover();
  await expect(product).toBeVisible();
  await page.locator('#content h1').hover();
  await expect(product).toBeHidden();
  await systemIcon.press('Enter');
  await expect(groups).toBeVisible();
  await groups.focus();
  await groups.press('Escape');
  await expect(groups).toBeHidden();
  await expect(systemIcon).toBeFocused();
  await toggle.press('Space');
  await expect(nav).not.toHaveAttribute('data-nova-nav-rail');
  await expect(toggle).toBeFocused();
  await expect(filter).toHaveValue('无匹配');
});

test('dashboard applications and recent actions start collapsed and remain usable at narrow widths', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/dashboard/');
  await expect(page.getByRole('link', { name: '列表与批量操作', exact: true })).toHaveCount(0);
  await expect(page.getByRole('link', { name: '打开表单演示', exact: true })).toHaveCount(0);
  const directory = page.locator('#content-main.nova-dashboard-apps');
  const catalog = directory.locator('.app-catalog');
  const auth = directory.locator('.app-auth');
  const summary = catalog.locator('summary');
  const product = catalog.locator('.model-product');
  const add = product.getByRole('link', { name: '新增', exact: true });
  const change = product.getByRole('link', { name: '修改', exact: true });
  const recent = page.locator('.nova-dashboard-recent');
  const recentSummary = recent.locator(':scope > summary');
  const recentLog = recent.locator('#recent-actions-module');
  await expect(directory.locator('details[open]')).toHaveCount(0);
  await expect(summary).toHaveText('商品示例');
  await expect(product).toBeHidden();
  await expect(recentSummary).toHaveText('最近动作');
  await expect(recentLog).toBeHidden();
  await recentSummary.press('Enter');
  await expect(recentLog).toBeVisible();
  await recentSummary.press('Space');
  await expect(recentLog).toBeHidden();
  const catalogBox = await catalog.boundingBox();
  const authBox = await auth.boundingBox();
  expect(catalogBox.x + catalogBox.width).toBeLessThan(authBox.x);

  await summary.press('Enter');
  await expect(add).toHaveAttribute('href', '/admin/catalog/product/add/');
  await expect(add).toHaveAccessibleDescription('商品');
  await expect(change).toHaveAttribute('href', '/admin/catalog/product/');
  await expect(catalog.getByRole('link', { name: '查看应用' })).toHaveAttribute('href', '/admin/catalog/');

  await page.setViewportSize({ width: 320, height: 800 });
  await expect.poll(() => product.evaluate(row => {
    const productBox = row.getBoundingClientRect();
    const nameBox = row.querySelector('.nova-dashboard-model-name').getBoundingClientRect();
    const changeBox = row.querySelector('.nova-dashboard-model-actions a:last-child').getBoundingClientRect();
    return {
      aligned: nameBox.top >= changeBox.top && nameBox.bottom <= changeBox.bottom,
      fits: changeBox.right <= productBox.right && productBox.right <= 320,
    };
  })).toEqual({ aligned: true, fits: true });
  await summary.click();
  await expect(product).toBeHidden();
  await recentSummary.click();
  await expect(recentLog).toBeVisible();
  const recentBox = await recent.boundingBox();
  expect(recentBox.x + recentBox.width).toBeLessThanOrEqual(320);
  await auth.locator('summary').click();
  await expect(auth.locator('.model-user')).toBeVisible();
  await summary.click();
  await change.click();
  await expect(page).toHaveURL(/\/admin\/catalog\/product\/$/);
});

test('dashboard status chart shows data on demand and falls back to the table if drawing fails', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/dashboard/');
  const chart = page.getByRole('region', { name: '可见商品状态分布' });
  const canvas = chart.locator('canvas');
  const table = chart.getByRole('table');
  const summary = chart.getByText('图表数据', { exact: true });
  await expect(canvas).toBeVisible();
  await expect(table).toBeHidden();
  await summary.click();
  await expect(table).toBeVisible();
  await expect(table.getByRole('link', { name: '草稿' })).toHaveAttribute('href', /status__exact=draft/);
  await summary.click();
  await expect(table).toBeHidden();
  await expect(canvas).toBeVisible();
  const bar = await canvas.evaluate(element => {
    const { x, base, y } = window.Chart.getChart(element).getDatasetMeta(0).data[0];
    return { x: (x + base) / 2, y };
  });
  await canvas.click({ position: bar });
  await page.waitForURL(url => url.searchParams.get('status__exact') === 'draft');

  await page.route('**/nova_admin/vendor/chartjs/chart.umd.min.js', route => route.abort());
  await page.goto('/admin/');
  await expect(chart.locator('.nova-chart-load-error')).toBeVisible();
  await expect(canvas).toBeHidden();
  await expect(table.getByRole('link', { name: '草稿' })).toBeVisible();
});

for (const [profile, width, controlHeight] of [
  ['default-standard-light', 1440, 40],
  ['default-compact-dark', 1440, 32],
  ['default-compact-dark', 390, 44],
]) {
  test(`pagination and workspace controls share heights at ${profile} ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`/case/${profile}/list/`);
    const size = page.locator('.nova-pagination-size');
    const lookup = page.locator('.nova-workspace__filters');
    const prices = page.locator('.ops-search');
    const cases = [
      [null, [size.getByRole('combobox'), size.getByRole('button')]],
      ['/admin/catalog/product/workspace/?q=Orbit', [lookup.locator('[name=q]'), lookup.getByRole('button')]],
      ['/admin/operations/prices/', [
        prices.locator('[name=q]'), prices.getByRole('combobox'), prices.getByRole('button'),
      ]],
    ];
    for (const [path, controls] of cases) {
      if (path) await page.goto(path);
      for (const control of controls) {
        await expect(control).toBeVisible();
        const box = await control.boundingBox();
        expect(Math.round(box.height)).toBe(controlHeight);
      }
    }
  });
}

test('news list uses matching filter and options buttons on desktop and mobile', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/list/');
  await page.goto('/admin/catalog/newsitem/');
  const tools = page.locator('#toolbar .nova-changelist-controls');
  const filter = tools.locator('.nova-filter-toggle');
  const menu = tools.locator('.nova-list-options');
  const options = menu.locator(':scope > summary');
  const panel = page.locator('#changelist-filter');
  for (const width of [1280, 390, 320]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(filter).toBeVisible();
    await expect(options).toBeVisible();
    const controls = await tools.locator('.nova-filter-toggle, .nova-list-options > summary').evaluateAll(elements =>
      elements.map(element => {
        const { width, height, y } = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        const icon = getComputedStyle(element, '::before');
        return {
          width: Math.round(width), height: Math.round(height), y: Math.round(y),
          font: style.font, border: style.border, radius: style.borderRadius,
          background: style.backgroundColor, iconWidth: icon.width, iconHeight: icon.height,
        };
      }),
    );
    expect(controls[0]).toEqual(controls[1]);
    expect(controls[0].height).toBeGreaterThanOrEqual(width < 480 ? 44 : 36);
    if (width === 1280) {
      const search = await page.locator('#changelist-search input[type=submit]').boundingBox();
      expect(Math.abs(controls[0].y - Math.round(search.y))).toBeLessThanOrEqual(1);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await filter.press('Enter');
  await expect(filter).toHaveAttribute('aria-expanded', 'false');
  await expect(panel).toBeHidden();
  await options.press('Enter');
  await expect(menu).toHaveAttribute('open', '');
  await options.press('Escape');
  await expect(menu).not.toHaveAttribute('open');
  await expect(options).toBeFocused();
  await filter.press('Enter');
  await expect(panel).toBeVisible();
});

test('member batch action opens the Nova dropdown once with pointer or keyboard', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/list/');
  await page.goto('/admin/catalog/memberprofile/');
  const label = page.locator('#changelist-form .actions > label');
  const source = label.locator('select[name=action]');
  const choice = label.locator('.nova-choice-control').getByRole('combobox');
  const popup = page.locator('.nova-choice-dropdown').getByRole('listbox');
  await source.evaluate(select => {
    select.dataset.activated = 'false';
    select.addEventListener('click', event => {
      select.dataset.activated = 'true';
      // Observe label forwarding without launching an operating-system picker.
      event.preventDefault();
    });
  });

  await choice.click();
  await expect(popup).toHaveCount(1);
  await expect(popup).toBeVisible();
  expect(await source.getAttribute('data-activated')).toBe('false');
  await choice.press('Escape');
  await expect(popup).toBeHidden();

  await label.evaluate(element => element.click());
  await expect(choice).toBeFocused();
  expect(await source.getAttribute('data-activated')).toBe('false');
  await choice.press('Enter');
  await expect(popup).toBeVisible();
  await choice.press('ArrowDown');
  await choice.press('Enter');
  await expect(source).toHaveValue('delete_selected');
  await expect(popup).toBeHidden();
});

test('ordinary form choices share the Nova dropdown and dispatch native form events', async ({ page }) => {
  await page.goto('/case/default-standard-light/form/');
  const image = page.locator('#id_image_key');
  const choice = page.locator('#id_image_key + .nova-choice-control').getByRole('combobox');
  await expect(choice).toBeVisible();
  await expect(page.locator('#id_category + .select2').getByRole('combobox')).toBeVisible();
  await expect(page.locator('#id_tags_from + .nova-choice-control')).toHaveCount(0);
  await image.evaluate(select => {
    for (const name of ['input', 'change']) {
      select.form.addEventListener(name, event => {
        if (event.target === select) select.dataset[name] = select.value;
      });
    }
  });
  const initial = await image.inputValue();
  const nextOption = image.locator('option:not(:checked):not([value=""])').first();
  const next = await nextOption.textContent();
  const nextValue = await nextOption.getAttribute('value');
  await choice.click();
  await expect(page.locator('.nova-choice-dropdown').getByRole('listbox')).toBeVisible();
  await page.getByRole('option', { name: next, exact: true }).click();
  await expect(image).toHaveValue(nextValue);
  await expect(image).toHaveAttribute('data-input', nextValue);
  await expect(image).toHaveAttribute('data-change', nextValue);
  await expect(choice).toHaveText(next);
  await image.evaluate(select => select.form.reset());
  await expect(image).toHaveValue(initial);
  await expect(choice).not.toHaveText(next);
});

test('user form lays out section tabs beside the fields and saves edits across tabs', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/user-form/');
  const tablist = page.getByRole('tablist', { name: '表单导航' });
  const tabs = tablist.getByRole('tab');
  await expect(tabs).toHaveCount(4);
  for (const [title, description] of [
    ['账户信息', '用户名与密码'],
    ['个人信息', '姓名与电子邮件'],
    ['权限', '状态、用户组与权限'],
    ['重要日期', '上次登录与加入日期'],
  ]) {
    const tab = tablist.getByRole('tab', { name: title, exact: true });
    await expect(tab.getByText(description, { exact: true })).toBeVisible();
    await expect(tab).toHaveAccessibleDescription(description);
    await expect(tab.locator('svg[aria-hidden="true"]')).toBeVisible();
  }
  await expect(tablist.locator('[data-nova-tab-error]')).toHaveCount(0);
  await expect(tablist).toHaveAttribute('aria-orientation', 'vertical');
  const account = page.getByRole('tabpanel', { name: '账户信息' });
  const rail = await tablist.boundingBox();
  const panel = await account.boundingBox();
  expect(rail.x + rail.width).toBeLessThan(panel.x);
  await expect(account.locator('#id_username')).toHaveValue('sample-profile');
  await expect(page.getByRole('tabpanel')).toHaveCount(1);

  const password = account.locator('.field-password #id_password');
  const passwordInfo = password.locator(':scope > p').first();
  const resetPassword = password.locator('a.button');
  await expect(passwordInfo.locator('bdi').last()).toBeVisible();
  await expect(resetPassword).toHaveText('重置密码');
  for (const width of [1280, 320]) {
    await page.setViewportSize({ width, height: 800 });
    const infoBox = await passwordInfo.boundingBox();
    const actionBox = await resetPassword.boundingBox();
    expect(actionBox.y - (infoBox.y + infoBox.height)).toBeGreaterThanOrEqual(12);
    expect(infoBox.x + infoBox.width).toBeLessThanOrEqual(width);
    expect(await passwordInfo.evaluate(element => element.scrollWidth)).toBeLessThanOrEqual(
      await passwordInfo.evaluate(element => element.clientWidth),
    );
  }
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(tablist).toHaveAttribute('aria-orientation', 'vertical');

  await tabs.first().press('ArrowDown');
  await expect(tabs.nth(1)).toBeFocused();
  const email = page.locator('#id_email');
  await email.fill('invalid-email');
  await tabs.last().click();
  const dates = page.getByRole('tabpanel', { name: '重要日期' });
  const joined = dates.locator('.field-date_joined .nova-datetime-trigger');
  const lastLogin = dates.locator('.field-last_login .nova-datetime-trigger');
  const picker = page.getByRole('dialog', { name: '选择日期和时间' });
  await expect(dates.locator('.nova-datetime-trigger')).toHaveCount(2);
  await expect(page.locator('#id_date_joined_0')).toBeHidden();
  await expect(joined).toBeVisible();
  await page.clock.setFixedTime(new Date('2026-11-30T18:17:00Z'));
  await lastLogin.click();
  await expect(picker.getByText('时区：Asia/Shanghai')).toBeVisible();
  await expect(picker.locator('th')).toHaveText(['一', '二', '三', '四', '五', '六', '日']);
  await picker.getByRole('button', { name: '设为当前时间' }).click();
  await expect(picker.getByRole('textbox').first()).toHaveValue('2026/12/01');
  await expect(picker.getByRole('textbox').last()).toHaveValue(/^02:17(?::00)?$/);
  await page.keyboard.press('Escape');
  await expect(lastLogin).toBeFocused();
  await expect(page.locator('#id_last_login_0')).toHaveValue('');

  await joined.click();
  await picker.getByRole('textbox').first().fill('2026/11/19');
  await picker.getByRole('textbox').last().fill('14:38');
  await picker.locator('.calendar td a').getByText('20', { exact: true }).click();
  await picker.getByRole('button', { name: '应用', exact: true }).click();
  await expect(joined).toHaveText('2026/11/20 14:38');
  await page.locator('input[name="_continue"]').click();
  await expect(page.locator('.errornote')).toBeVisible();
  await expect(tabs.nth(1)).toHaveAttribute('aria-selected', 'true');
  await expect(tabs.nth(1)).toHaveAccessibleDescription(/姓名与电子邮件 .+/);
  await expect(tablist.locator('[data-nova-tab-error]')).toHaveCount(1);
  await expect(email).toBeFocused();
  await email.fill('sample-profile@example.invalid');
  await tabs.nth(2).click();
  await expect(page.locator('#id_user_permissions_from')).toBeVisible();
  await page.locator('input[name="_continue"]').click();
  await expect(page.locator('.messagelist .success')).toBeVisible();
  await tabs.last().click();
  await expect(joined).toHaveText('2026/11/20 14:38');
  await tabs.nth(1).click();
  await expect(email).toHaveValue('sample-profile@example.invalid');

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(tablist).toHaveAttribute('aria-orientation', 'horizontal');
  await expect(tabs.nth(2).getByText('状态、用户组与权限')).toBeVisible();
  await tabs.nth(1).press('ArrowRight');
  await expect(tabs.nth(2)).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('#id_user_permissions_from')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.reload();
  await expect(tabs.nth(2)).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('#id_user_permissions_from')).toBeVisible();
});

test('date-only and datetime fields share the same picker and preserve dates on save', async ({ page }) => {
  await page.goto('/case/locale-zh-hans/user-form/');
  await page.getByRole('tab', { name: '重要日期' }).click();
  const dateTimeTrigger = page.locator('.field-date_joined .nova-datetime-trigger');
  const pickerStyles = element => {
    const { width, color, backgroundColor, border, borderRadius, padding, fontFamily } = getComputedStyle(element);
    return { width, color, backgroundColor, border, borderRadius, padding, fontFamily };
  };
  const triggerStyle = await dateTimeTrigger.evaluate(pickerStyles);
  await dateTimeTrigger.click();
  const dateTimeDialog = page.getByRole('dialog', { name: '选择日期和时间' });
  await expect(dateTimeDialog.getByRole('textbox')).toHaveCount(2);
  const dialogStyle = await dateTimeDialog.evaluate(pickerStyles);

  await page.goto('/admin/catalog/newsitem/3001/change/');
  await page.clock.setFixedTime(new Date('2026-11-30T18:17:00Z'));
  const dateField = page.locator('.field-published_on');
  const dateTrigger = dateField.locator('.nova-datetime-trigger');
  const source = dateField.locator('input[name=published_on]');
  const picker = page.getByRole('dialog', { name: '选择一个日期' });
  await expect(dateTrigger).toHaveText('2026/09/30');
  await expect(source).toBeHidden();
  await expect(dateField.locator('.datetimeshortcuts')).toHaveCount(0);
  expect(await dateTrigger.evaluate(pickerStyles)).toEqual(triggerStyle);
  await dateField.locator('label[for^="nova-datetime-"]').click();
  await expect(picker.getByRole('textbox')).toHaveCount(1);
  expect(await picker.evaluate(pickerStyles)).toEqual(dialogStyle);
  await expect(picker.locator('th')).toHaveText(['一', '二', '三', '四', '五', '六', '日']);
  await expect(picker.locator('.calendar td.selected')).toHaveText('30');
  await picker.locator('[data-month="1"]').click();
  await expect(picker.locator('caption')).toHaveText('十月 2026');
  await picker.locator('[data-month="-1"]').click();
  await expect(picker.locator('caption')).toHaveText('九月 2026');
  await picker.locator('.calendar td a').getByText('29', { exact: true }).click();
  await expect(picker.getByRole('textbox')).toHaveValue('2026/09/29');
  await page.keyboard.press('Escape');
  await expect(dateTrigger).toBeFocused();
  await expect(source).toHaveValue('2026/09/30');

  await page.setViewportSize({ width: 320, height: 740 });
  await dateTrigger.click();
  const panel = await picker.boundingBox();
  expect(panel.x).toBeGreaterThanOrEqual(0);
  expect(panel.x + panel.width).toBeLessThanOrEqual(320);
  for (const [label, day] of [['昨天', '2026/11/30'], ['今天', '2026/12/01'], ['明天', '2026/12/02']]) {
    await picker.getByRole('button', { name: label }).click();
    await expect(picker.getByRole('textbox')).toHaveValue(day);
  }
  await picker.getByRole('button', { name: '清空', exact: true }).click();
  await expect(picker.getByRole('textbox')).toHaveValue('');
  await picker.getByRole('button', { name: '今天' }).click();
  await picker.getByRole('button', { name: '应用', exact: true }).click();
  await expect(dateTrigger).toHaveText('2026/12/01');
  await expect(source).toHaveValue('2026/12/01');
  await page.locator('input[name="_continue"]').click();
  await expect(page.locator('.messagelist .success')).toBeVisible();
  await expect(dateTrigger).toHaveText('2026/12/01');
});

test('analysis filters align and both calendars preserve the applied range', async ({ page }) => {
  await page.setViewportSize({ width: 1063, height: 2364 });
  await page.goto('/case/locale-zh-hans/list/');
  await page.goto('/admin/catalog/product/analysis/?chart_days=7#product-activity-range');
  const filters = page.locator('#product-chart-filters');
  const dates = filters.locator('.nova-datetime-trigger');
  const apply = filters.locator(':scope > button[type=submit]');
  const dialog = page.getByRole('dialog');
  const lastDay = await filters.locator('[name=chart_end]').getAttribute('max');
  const controls = filters.locator('[role=combobox], .nova-datetime-trigger, :scope > button[type=submit]');
  await expect(controls).toHaveCount(6);
  const boxes = await controls.evaluateAll(elements => elements.map(element => {
    const { x, y, bottom, width, height } = element.getBoundingClientRect();
    return { x: Math.round(x), y, bottom, width: Math.round(width), height: Math.round(height) };
  }));
  // The list's GET controls now share a right sidebar, with one control per row.
  expect(boxes[0].height).toBe(40);
  expect(boxes.map(({ x, width, height }) => [x, width, height]))
    .toEqual(Array(6).fill([boxes[0].x, boxes[0].width, boxes[0].height]));
  for (let index = 1; index < boxes.length; index++) {
    expect(boxes[index].y).toBeGreaterThan(boxes[index - 1].bottom);
  }
  const sidebar = await page.locator('.nova-workspace__filter-sidebar').boundingBox();
  const results = await page.locator('.nova-workspace__list-main').boundingBox();
  expect(sidebar.x).toBeGreaterThanOrEqual(results.x + results.width);
  expect(await filters.locator('.select2-selection__rendered').evaluateAll(labels =>
    labels.every(label => label.scrollWidth <= label.clientWidth))).toBe(true);
  for (const trigger of [dates.first(), dates.last()]) {
    await trigger.click();
    const field = await trigger.boundingBox();
    const calendar = await dialog.boundingBox();
    expect(calendar.y - (field.y + field.height)).toBeGreaterThanOrEqual(0);
    expect(calendar.y - (field.y + field.height)).toBeLessThanOrEqual(8);
    // A narrow right sidebar permits the existing inline flip to align right edges.
    expect(Math.min(Math.abs(calendar.x - field.x), Math.abs(calendar.x + calendar.width - field.x - field.width)))
      .toBeLessThanOrEqual(1);
    expect(calendar.x).toBeGreaterThanOrEqual(0);
    expect(calendar.x + calendar.width).toBeLessThanOrEqual(1063);
    await dialog.getByRole('textbox').fill(lastDay);
    await dialog.locator('[data-apply]').click();
    await expect(trigger).toHaveText(lastDay);
  }
  await apply.click();
  await expect(page).toHaveURL(url => url.searchParams.get('chart_start') === lastDay
    && url.searchParams.get('chart_end') === lastDay);
  await page.setViewportSize({ width: 390, height: 844 });
  const mobileStart = await dates.first().boundingBox();
  const mobileEnd = await dates.last().boundingBox();
  expect(mobileEnd.y).toBeGreaterThanOrEqual(mobileStart.y + mobileStart.height);
  expect(mobileStart.x).toBeCloseTo(mobileEnd.x, 0);
  expect(mobileStart.width).toBeCloseTo(mobileEnd.width, 0);
  expect(mobileStart.height).toBeCloseTo(mobileEnd.height, 0);
  await dates.last().click();
  const panel = await dialog.boundingBox();
  expect(Math.abs(panel.x + panel.width / 2 - 195)).toBeLessThanOrEqual(1);
  expect(panel.width).toBeLessThan(390);
  expect(panel.height).toBeLessThan(844);
  await dialog.locator('[data-clear]').click();
  await page.keyboard.press('Escape');
  await expect(dates.last()).toBeFocused();
  await expect(dates.last()).toHaveText(lastDay);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('RTL product form tabs preserve edits and support keyboard navigation', async ({ page }) => {
  await page.goto('/case/rtl/form/');
  const field = page.locator('#id_sku');
  await field.fill('SKU-منتج-123');
  await expect(field).toHaveValue('SKU-منتج-123');
  const tabs = page.getByRole('tablist').getByRole('tab');
  await expect(tabs).toHaveCount(4);
  await expect(page.locator('.inline-group')).toBeHidden();
  await tabs.last().click();
  await expect(tabs.last()).toBeFocused();
  await expect(tabs.last()).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('.inline-group')).toBeVisible();
  await tabs.last().press('ArrowRight');
  await expect(tabs.nth(2)).toHaveAttribute('aria-selected', 'true');
  await tabs.first().click();
  await expect(field).toHaveValue('SKU-منتج-123');
  await tabs.nth(1).click();
  await page.locator('#id_price').fill('-1');
  await tabs.last().click();
  await page.locator('input[name="_save"]').click();
  await expect(page.locator('.errornote')).toBeVisible();
  await expect(tabs.nth(1)).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('#id_price')).toBeVisible();
  await expect(field).toHaveValue('SKU-منتج-123');
});

test('RTL Markdown editing and optional verification dialogs at mobile width', async ({ page }) => {
  await page.goto('/case/rtl/login/');
  await page.setViewportSize({ width: 320, height: 740 });
  for (const kind of ['image', 'slider']) {
    await page.goto('/components/' + kind + '/');
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
    const notes = page.locator('#notes');
    await expect(notes).toHaveAccessibleName('ملاحظات');
    await notes.focus();
    await notes.press('ControlOrMeta+a');
    await page.locator('.nova-md-bold').click();
    await expect(notes).toHaveValue('**منتج SKU-123**');
    const submit = page.locator('#login-form [type=submit]');
    await submit.click();
    const dialog = page.locator('.nova-captcha-dialog');
    await expect(dialog).toBeVisible();
    await expect(dialog.locator('h2')).toBeFocused();
    if (kind === 'image') {
      await expect(dialog.locator('.nova-captcha-image')).toBeVisible();
      await dialog.locator('summary').click();
      await expect(dialog.getByText('تعليمات بديلة لتسجيل الدخول')).toBeVisible();
    } else {
      await expect(dialog.locator('nova-slider')).toHaveAttribute('purpose', 'login');
      await expect(dialog.locator('[data-nova-captcha-unavailable]')).toBeVisible();
    }
    const box = await dialog.boundingBox();
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(320);
    await page.keyboard.press('Escape');
    await expect(submit).toBeFocused();
  }
});
