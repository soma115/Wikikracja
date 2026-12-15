// Dashboard tile visibility: hide/show persists across reloads (server-side).
// Relies on e2e/auth.setup.js for storageState.
const { test, expect } = require('@playwright/test');

test.describe('dashboard tile visibility', () => {
    test('toggling a tile persists across reloads', async ({ page }) => {
        const tileId = 'bookmarks';
        const tileSelector = `#dashboard-grid [data-tile-id="${tileId}"]`;
        const rowSelector = `#dashboard-tiles-panel .tw-dashboard-tile-item[data-tile-ref="${tileId}"]`;

        async function isTileHidden(p) {
            const tile = p.locator(tileSelector);
            return tile.evaluate((el) => el.classList.contains('tw-d-none'));
        }

        async function toggleTile(p) {
            const toggle = p.locator('#dashboard-tiles-toggle');
            if (await p.locator('#dashboard-tiles-panel').isHidden()) {
                await toggle.click();
            }
            const row = p.locator(rowSelector);
            await expect(row).toBeVisible();
            const saved = p.waitForResponse(
                (resp) => resp.url().includes('/dashboard-tiles/') && resp.request().method() === 'POST',
                { timeout: 15000 }
            );
            await row.click();
            await saved;
        }

        await page.goto('/');
        await page.waitForSelector('#dashboard-tiles-toggle', { timeout: 15000 });

        const initiallyHidden = await isTileHidden(page);

        // Toggle the tile and expect the state to flip immediately.
        await toggleTile(page);
        expect(await isTileHidden(page)).toBe(!initiallyHidden);

        // The state survives a reload (server-side persistence).
        await page.reload();
        await page.waitForSelector('#dashboard-tiles-toggle', { timeout: 15000 });
        expect(await isTileHidden(page)).toBe(!initiallyHidden);

        // Restore the original state and verify it persists too.
        await toggleTile(page);
        expect(await isTileHidden(page)).toBe(initiallyHidden);

        await page.reload();
        await page.waitForSelector('#dashboard-tiles-toggle', { timeout: 15000 });
        expect(await isTileHidden(page)).toBe(initiallyHidden);
    });
});
