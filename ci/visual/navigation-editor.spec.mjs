import { expect, test } from '@playwright/test';

const start = '/case/navigation/nav-original/';
const model = (page, key) => page.locator(`#nav-sidebar tr[data-nova-model-key="${key}"]`);
const product = page => model(page, 'catalog.product');
const caption = node => node.locator(':scope > summary .nova-nav-label');
const editButton = page => page.locator('[data-nova-editor-open]');

async function openEditor(page) {
  await editButton(page).click();
  const editor = page.locator('#nova-navigation-editor');
  await expect(editor).toBeVisible();
  return editor;
}

// Resolve the opaque stable ID by the entry's current display name, as rendered
// from the real permission-filtered Django sidebar (including translated names).
async function entry(editor, name) {
  const ids = await editor.locator('.nova-editor-label').evaluateAll((inputs, name) =>
    inputs.filter(input => input.value === name).map(input => input.closest('[data-nova-editor-id]').dataset.novaEditorId), name);
  expect(ids, name).toHaveLength(1);
  return editor.locator(`[data-nova-editor-id="${ids[0]}"]`);
}

const row = node => node.locator(':scope > .nova-editor-row');
const labelInput = node => row(node).locator('input');
const order = (parent, children, attribute) => parent.locator(children).evaluateAll(
  (elements, name) => elements.map(element => element.getAttribute(name)), attribute);
const editorOrder = node => order(node.locator('..'), ':scope > [data-nova-editor-id]', 'data-nova-editor-id');

async function dragBefore(page, source, target) {
  const handle = row(source).locator('.nova-editor-handle');
  await handle.scrollIntoViewIfNeeded();
  await row(target).scrollIntoViewIfNeeded();
  const from = await handle.boundingBox();
  const to = await row(target).boundingBox();
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  try {
    await page.mouse.move(to.x + to.width / 2, to.y + to.height / 4, { steps: 14 });
  } finally {
    await page.mouse.up();
  }
}

test('drag and keyboard moves keep navigation within each parent across reloads', async ({ page }) => {
  await page.goto(start);
  const nav = page.locator('#nav-sidebar');
  const work = nav.locator('[data-nova-nav-section="work"]');
  const catalog = work.locator('[data-nova-nav-app="catalog"]');
  const apps = await order(work, '[data-nova-nav-app]', 'data-nova-nav-app');
  const sections = await order(nav, '[data-nova-nav-section]', 'data-nova-nav-section');
  const models = await order(catalog, '[data-nova-model-key]', 'data-nova-model-key');
  const modelNames = await catalog.locator('.nova-nav-model-label').allTextContents();
  const editor = await openEditor(page);
  const first = await entry(editor, modelNames[0]);
  const second = await entry(editor, modelNames[1]);
  const original = await editorOrder(first);
  await dragBefore(page, second, first);
  expect(await editorOrder(first)).toEqual([...original].reverse());

  // The page renders a real model in another app. Dropping there must neither
  // move the row to that app nor silently put it back into its original order.
  const foreignLabel = await model(page, 'auth.group').locator('.nova-nav-model-label').textContent();
  await dragBefore(page, second, await entry(editor, foreignLabel));
  expect(await editorOrder(first)).toEqual([...original].reverse());

  const firstApp = work.locator(`[data-nova-nav-app="${apps[0]}"]`);
  const appEntry = await entry(editor, await caption(firstApp).textContent());
  await row(appEntry).locator('.nova-editor-down').press('Enter');
  const sectionEntry = await entry(editor, await caption(nav.locator(`[data-nova-nav-section="${sections[0]}"]`)).textContent());
  await row(sectionEntry).locator('.nova-editor-down').press('Enter');
  await editor.locator('[data-nova-editor-save]').click();
  await page.reload();
  await expect(editButton(page)).toBeVisible();
  expect(await order(nav, '[data-nova-nav-section]', 'data-nova-nav-section')).toEqual([...sections].reverse());
  expect(await order(work, '[data-nova-nav-app]', 'data-nova-nav-app')).toEqual([...apps].reverse());
  expect(await order(catalog, '[data-nova-model-key]', 'data-nova-model-key')).toEqual([...models].reverse());
  await expect(model(page, 'auth.group')).toHaveCount(1);

  await openEditor(page);
  await editor.locator('[data-nova-editor-reset]').click();
  await editor.locator('[data-nova-editor-cancel]').click();
  expect(await order(nav, '[data-nova-nav-section]', 'data-nova-nav-section')).toEqual([...sections].reverse());
  await openEditor(page);
  await editor.locator('[data-nova-editor-reset]').click();
  await editor.locator('[data-nova-editor-save]').click();
  await page.reload();
  expect(await order(nav, '[data-nova-nav-section]', 'data-nova-nav-section')).toEqual(sections);
  expect(await order(work, '[data-nova-nav-app]', 'data-nova-nav-app')).toEqual(apps);
  expect(await order(catalog, '[data-nova-model-key]', 'data-nova-model-key')).toEqual(models);
});

test('renaming updates links, search, shortcuts and desktop width without changing destinations', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(start);
  const nav = page.locator('#nav-sidebar');
  const link = product(page).locator('th a');
  const original = await link.locator('.nova-nav-model-label').textContent();
  const destination = await link.getAttribute('href');
  const alias = 'International purchasing and catalogue reconciliation';
  const favorite = nav.locator('[data-nova-favorites] [data-nova-shortcut-model="catalog.product"] a');
  const common = nav.locator('[data-nova-common-models] [data-nova-shortcut-model="catalog.product"] a');
  await product(page).locator('[data-nova-favorite]').click();
  await expect(favorite).toBeVisible();
  const width = (await nav.boundingBox()).width;
  const work = nav.locator('[data-nova-nav-section="work"]');
  const app = work.locator('[data-nova-nav-app="catalog"]');
  const originalSection = await caption(work).textContent();
  const sectionAlias = 'Merchandising division';
  const editor = await openEditor(page);
  await labelInput(await entry(editor, originalSection)).fill(sectionAlias);
  await labelInput(await entry(editor, await caption(app).textContent())).fill('Records');
  await labelInput(await entry(editor, original)).fill(alias);
  await editor.locator('[data-nova-editor-save]').click();
  await expect(caption(work)).toHaveText(sectionAlias);
  await expect(caption(app)).toHaveText('Records');
  for (const item of [link, common, favorite]) {
    await expect(item.locator('.nova-nav-model-label')).toHaveText(alias);
    await expect(item).toHaveAttribute('href', destination);
  }
  await expect.poll(async () => (await nav.boundingBox()).width).toBeGreaterThan(width);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(1440);
  const filter = nav.locator('#nav-filter');
  await filter.fill('no-such-navigation-model');
  await expect(link).toBeHidden();
  for (const query of [original, 'reconciliation', sectionAlias, 'Records']) {
    await filter.fill(query);
    await expect(link).toBeVisible();
  }
  await filter.fill('');
  await page.locator('[data-nova-command-open]').click();
  const palette = page.locator('#nova-command-palette');
  for (const query of [original, 'reconciliation', originalSection, sectionAlias]) {
    await palette.locator('[data-nova-command-query]').fill(query);
    await expect(palette.locator('[data-nova-command-results] a').filter({ hasText: alias })).toHaveCount(1);
  }
  await page.keyboard.press('Escape');
  await page.reload();
  await expect(favorite.locator('.nova-nav-model-label')).toHaveText(alias);
  const changed = await openEditor(page);
  await labelInput(await entry(changed, alias)).fill('Discarded draft');
  await page.keyboard.press('Control+k');
  await expect(palette).toBeHidden();
  await page.keyboard.press('Escape');
  await expect(changed).toBeHidden();
  await expect(editButton(page)).toBeFocused();
  await expect(link.locator('.nova-nav-model-label')).toHaveText(alias);
});

test('preferences follow the current account and only decorate its currently authorized tree', async ({ page }) => {
  await page.goto(start);
  const nav = page.locator('#nav-sidebar');
  const catalog = nav.locator('[data-nova-nav-app="catalog"]');
  const originalScope = await nav.getAttribute('data-nova-nav-scope');
  const originalKeys = await order(catalog, '[data-nova-model-key]', 'data-nova-model-key');
  const editor = await openEditor(page);
  const second = await entry(editor, await model(page, originalKeys[1]).locator('.nova-nav-model-label').textContent());
  await row(second).locator('.nova-editor-up').click();
  const originalName = await product(page).locator('.nova-nav-model-label').textContent();
  await labelInput(await entry(editor, originalName)).fill('Only my products');
  await editor.locator('[data-nova-editor-save]').click();
  await product(page).locator('[data-nova-favorite]').click();
  await page.goto('/case/navigation/list/'); // The same origin and browser, a different signed-in user.
  await expect(editButton(page)).toBeVisible();
  expect(await nav.getAttribute('data-nova-nav-scope')).not.toBe(originalScope);
  await expect(product(page).locator('.nova-nav-model-label')).toHaveText(originalName);
  await page.goto('/case/navigation/nav-expanded/');
  await expect(product(page).locator('.nova-nav-model-label')).toHaveText('Only my products');
  await expect(nav).toHaveAttribute('data-nova-nav-scope', originalScope);
  expect(await order(catalog, '[data-nova-model-key]', 'data-nova-model-key')).toEqual([...originalKeys].reverse().concat('catalog.tag'));
  await page.goto('/case/navigation/nav-revoked/');
  await expect(editButton(page)).toBeVisible();
  await expect(product(page)).toHaveCount(0);
  await expect(nav.locator('[data-nova-shortcut-model="catalog.product"]')).toHaveCount(0);
  await openEditor(page);
  expect(await editor.locator('input').evaluateAll(inputs => inputs.map(input => input.value))).not.toContain('Only my products');
  await editor.locator('[data-nova-editor-cancel]').click();
  await nav.locator('#nav-filter').fill('Only my products');
  await expect(nav.locator('a[href="/admin/catalog/product/"]:visible')).toHaveCount(0);
});

test('storage errors retain the current edit on the page and explain its lifetime', async ({ page }) => {
  await page.addInitScript(() => {
    const setItem = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (key.startsWith('nova.admin.navigation.layout.v1.')) throw new DOMException('Storage full', 'QuotaExceededError');
      return setItem.call(this, key, value);
    };
  });
  await page.goto(start);
  const label = product(page).locator('.nova-nav-model-label');
  const original = await label.textContent();
  const editor = await openEditor(page);
  await labelInput(await entry(editor, original)).fill('Temporary alias');
  await editor.locator('[data-nova-editor-save]').click();
  await expect(label).toHaveText('Temporary alias');
  await expect(page.locator('[data-nova-editor-notice]')).toBeVisible();
  await openEditor(page);
  await expect(labelInput(await entry(editor, 'Temporary alias'))).toHaveValue('Temporary alias');
  await editor.locator('[data-nova-editor-cancel]').click();
  await page.reload();
  await expect(label).toHaveText(original);
});

test('editing a smaller authorized menu preserves the position of a temporarily hidden sibling', async ({ page }) => {
  await page.goto('/case/navigation/nav-expanded/');
  const catalog = page.locator('#nav-sidebar [data-nova-nav-app="catalog"]');
  const keys = () => order(catalog, '[data-nova-model-key]', 'data-nova-model-key');
  const defaults = await keys();
  const hidden = 'catalog.product';
  const visible = defaults.filter(key => key !== hidden);
  const hiddenFirst = defaults[0] !== hidden;
  const desired = [...visible].reverse();
  desired.splice(hiddenFirst ? 0 : desired.length, 0, hidden);
  let editor = await openEditor(page);
  // Move each entry to the front starting at the end of the desired order.
  for (const key of [...desired].reverse()) {
    const name = await model(page, key).locator('.nova-nav-model-label').textContent();
    const up = row(await entry(editor, name)).locator('.nova-editor-up');
    for (let i = 1; i < desired.length && await up.isEnabled(); i++) await up.click();
  }
  await editor.locator('[data-nova-editor-save]').click();
  expect(await keys()).toEqual(desired);
  await page.goto('/case/navigation/nav-revoked/');
  await expect(editButton(page)).toBeVisible();
  expect(await keys()).toEqual([...visible].reverse());
  editor = await openEditor(page);
  const name = await model(page, visible[0]).locator('.nova-nav-model-label').textContent();
  await row(await entry(editor, name)).locator('.nova-editor-up').click();
  await editor.locator('[data-nova-editor-save]').click();
  expect(await keys()).toEqual(visible);
  await page.goto('/case/navigation/nav-expanded/');
  await expect(editButton(page)).toBeVisible();
  expect(await keys()).toEqual(hiddenFirst ? [hidden, ...visible] : [...visible, hidden]);
});

test('two open editors retain independent saved renames across tabs', async ({ page, context }) => {
  await page.goto(start);
  const other = await context.newPage();
  await other.goto('/admin/catalog/category/');
  const firstEditor = await openEditor(page);
  const secondEditor = await openEditor(other);
  const names = await Promise.all(['catalog.category', 'catalog.product'].map(key =>
    model(page, key).locator('.nova-nav-model-label').textContent()));
  await labelInput(await entry(firstEditor, names[0])).fill('Category draft');
  await labelInput(await entry(secondEditor, names[1])).fill('Product draft');
  await firstEditor.locator('[data-nova-editor-save]').click();
  await expect(secondEditor).toBeVisible();
  await secondEditor.locator('[data-nova-editor-save]').click();
  for (const tab of [page, other]) {
    await expect(model(tab, 'catalog.category').locator('.nova-nav-model-label')).toHaveText('Category draft');
    await expect(product(tab).locator('.nova-nav-model-label')).toHaveText('Product draft');
  }
  await openEditor(page);
  await firstEditor.locator('[data-nova-editor-reset]').click();
  await firstEditor.locator('[data-nova-editor-save]').click();
  await expect(product(other).locator('.nova-nav-model-label')).toHaveText(names[1]);
  await other.close();
});

test.describe('mobile navigation editor', () => {
  test.use({ hasTouch: true, viewport: { width: 375, height: 667 } });

  test('a long Chinese menu scrolls inside the dialog and keeps Save available', async ({ page }) => {
    await page.goto('/case/locale-zh-hans/list/');
    await page.locator('#nova-mobile-nav-toggle').tap();
    await editButton(page).tap();
    const editor = page.locator('#nova-navigation-editor');
    const tree = editor.locator('[data-nova-editor-tree]');
    const save = editor.locator('[data-nova-editor-save]');
    await expect(editor).toBeVisible();
    await expect(editor.locator('#nova-editor-title')).toBeFocused();
    expect(await tree.evaluate(element => element.scrollHeight)).toBeGreaterThan(await tree.evaluate(element => element.clientHeight));
    const label = product(page).locator('.nova-nav-model-label');
    const input = labelInput(await entry(editor, await label.textContent()));
    await input.fill('  ');
    await save.tap();
    await expect(input).toHaveAttribute('aria-invalid', 'true');
    await input.fill('移动端商品目录');
    await tree.locator('input').last().scrollIntoViewIfNeeded();
    expect(await tree.evaluate(element => element.scrollTop)).toBeGreaterThan(0);
    await expect(save).toBeInViewport();
    const bounds = await editor.boundingBox();
    expect(bounds.x).toBeGreaterThanOrEqual(0);
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(375);
    expect(bounds.y + bounds.height).toBeLessThanOrEqual(667);
    await save.tap();
    await expect(editor).toBeHidden();
    await expect(label).toHaveText('移动端商品目录');
    await page.reload();
    await expect(label).toHaveText('移动端商品目录');
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
  });
});
