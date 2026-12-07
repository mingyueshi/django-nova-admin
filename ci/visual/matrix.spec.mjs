import { expect, test as base } from '@playwright/test';
import { palettes } from '../../dist/js/palette.js';

// Isolate rendering state between matrix tests to keep screenshots stable.
const test = base.extend({
  page: async ({ playwright, browserName, launchOptions, headless, channel, connectOptions }, use) => {
    const browserType = playwright[browserName];
    const browser = connectOptions
      ? await browserType.connect(connectOptions)
      : await browserType.launch({ ...launchOptions, headless, channel });
    try {
      // Playwright Test applies project.use (including contextOptions) to new contexts.
      const context = await browser.newContext();
      try {
        await use(await context.newPage());
      } finally {
        await context.close();
      }
    } finally {
      await browser.close();
    }
  },
});

const names =
  process.env.NOVA_VISUAL_SCOPE === 'full' ? palettes.map(([key]) => key) : ['default', 'teal'];
for (const palette of names) {
  for (const density of ['standard', 'compact']) {
    for (const mode of ['light', 'dark']) {
      const profile = [palette, density, mode].join('-');
      test(profile, async ({ page }) => {
        const failed = [];
        page.on('response', (response) => {
          if (response.status() >= 400) failed.push(response.url());
        });
        for (const [name, selector] of [
          ['login', '#login-form'],
          ['list', '#result_list'],
          ['error', '.errornote'],
        ]) {
          // Loading the compact list directly at desktop width lets Chromium reuse
          // a sticky header rasterized before its final fractional table position.
          // Cross the toolbar breakpoint once to paint the settled desktop layout.
          const desktopViewport = name === 'list' && density === 'compact' ? page.viewportSize() : null;
          if (desktopViewport) await page.setViewportSize({ ...desktopViewport, width: 1024 });
          await page.goto('/case/' + profile + '/' + (name === 'error' ? 'form' : name) + '/');
          if (name === 'error') {
            await page.locator('#id_name').fill('');
            await page.locator('input[name="_save"]').click();
          }
          await expect(page.locator(selector)).toBeVisible();
          await page.waitForLoadState('load');
          await expect(page.locator('body')).toHaveClass(
            new RegExp('nova-palette-' + palette + '\\b'),
          );
          await expect(page.locator('body')).toHaveClass(new RegExp('nova-mode-' + mode));
          expect(await page.locator('link[href$="enterprise-compact.css"]').count()).toBe(
            density === 'compact' ? 1 : 0,
          );
          await page.mouse.move(0, 0);
          await page.evaluate(async () => {
            await document.fonts.ready;
            await Promise.all(
              Array.from(document.images, async (image) => {
                image.loading = 'eager';
                await image.decode();
              }),
            );
          });
          if (desktopViewport) {
            await page.setViewportSize(desktopViewport);
            await page.evaluate(() => new Promise(resolve => {
              requestAnimationFrame(() => requestAnimationFrame(resolve));
            }));
          }
          if (name === 'error') {
            // Capture after error-field focus and image loading have finished scrolling.
            await page.evaluate(async () => {
              window.scrollTo({ top: 0, left: 0, behavior: 'instant' });
              await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            });
            expect(await page.evaluate(() => window.scrollY)).toBe(0);
          }
          await expect(page).toHaveScreenshot(profile + '-' + name + '.png');
        }
        expect(failed).toEqual([]);
      });
    }
  }
}
