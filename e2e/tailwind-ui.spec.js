// Regression / coverage tests for Tailwind UI components across desktop and mobile.
// Relies on e2e/auth.setup.js for storageState.
const { test, expect } = require('@playwright/test');

const DESKTOP = { width: 1280, height: 800 };
const MOBILE = { width: 393, height: 851 }; // Pixel 5-ish

async function waitForLayout(page) {
    await page.waitForSelector('.tw-layout-wrapper', { timeout: 15000 });
}

async function dismissNotificationBanner(page) {
    await page.evaluate(() => {
        const btn = document.getElementById('dismiss-blocked-banner') || document.getElementById('dismiss-notifications-banner');
        if (btn) btn.click();
    });
}

test.describe('desktop', () => {
    test.use({ viewport: DESKTOP });

    test('dashboard renders and layout is visible', async ({ page }) => {
        await page.goto('/');
        await waitForLayout(page);

        await expect(page.locator('.tw-layout-wrapper')).toBeVisible();
        await expect(page.locator('#sidebar')).toBeVisible();
        await expect(page.locator('.tw-topbar')).toBeVisible();
        await expect(page.locator('.tw-dashboard-grid')).toBeVisible();
        await expect(page.locator('[data-tile-id="community-map"]')).toBeVisible();
        await expect(page.locator('#community-map')).toBeVisible();
        await expect(page.locator('#community-map')).toHaveAttribute('data-map-display-only', 'true');
        const mapDragHandle = page.locator('[data-tile-id="community-map"] .tw-dashboard-tile-header .tw-drag-handle');
        await expect(mapDragHandle).toBeVisible();
        await mapDragHandle.hover({ trial: true });

        await expect(page.locator('#community-map')).toHaveClass(/leaflet-container/);
        const mapBounds = await page.locator('#community-map').boundingBox();
        await page.mouse.click(mapBounds.x + mapBounds.width / 2, mapBounds.y + mapBounds.height / 2);
        await expect(page).toHaveURL(/\/obywatele\/mapa\/$/);
        await expect(page.locator('#community-map')).toHaveAttribute('data-map-display-only', 'false');
        await expect(page.locator('body')).not.toHaveClass(/\bhtmx-settling\b/);
        await expect(page.locator('#community-map')).toHaveClass(/leaflet-container/);
    });

    test('community map refetches data after browser back', async ({ page }) => {
        const firstDataResponse = page.waitForResponse(
            response => response.url().includes('/obywatele/mapa/data/'),
            { timeout: 20000 }
        );
        await page.goto('/obywatele/mapa/');
        await waitForLayout(page);
        await firstDataResponse;

        await page.locator('#sidebar a[href="/bookkeeping/resource/"]').click();
        await expect(page).toHaveURL(/\/bookkeeping\/resource\/$/);

        const refreshedDataResponse = page.waitForResponse(
            response => response.url().includes('/obywatele/mapa/data/'),
            { timeout: 20000 }
        );
        await page.goBack();
        await refreshedDataResponse;

        await expect(page).toHaveURL(/\/obywatele\/mapa\/$/);
        await expect(page.locator('#community-map')).toHaveClass(/leaflet-container/);
        await expect(page.locator('#community-map .leaflet-map-pane')).toHaveCount(1);
    });

    test('theme toggle switches data-theme', async ({ page }) => {
        await page.goto('/');
        await waitForLayout(page);
        await dismissNotificationBanner(page);

        const before = await page.evaluate(() => document.documentElement.getAttribute('data-theme'));
        expect(['tokyo-night', 'light']).toContain(before);

        await page.evaluate(() => document.getElementById('theme-toggle-btn').click());

        await page.waitForFunction(
            (initial) => document.documentElement.getAttribute('data-theme') !== initial,
            before,
            { timeout: 5000 }
        );
        const after = await page.evaluate(() => document.documentElement.getAttribute('data-theme'));
        expect(after).not.toBe(before);
    });

    test('citizen list renders project list markup', async ({ page }) => {
        await page.goto('/obywatele/');
        await waitForLayout(page);

        const list = page.locator('[data-view-only="list"]');
        await expect(list).toBeVisible();
        await expect(list).toHaveClass(/tw-proposals-list/);
    });

    test('internal navigation preserves the authenticated audio document', async ({ page }) => {
        await page.goto('/');
        await waitForLayout(page);
        await page.evaluate(() => {
            window.__wkNavigationProbe = 'same-document';
            document.getElementById('global-citizens-audio-mute').dataset.navigationProbe = 'preserved';
            document.getElementById('global-citizens-audio-join').dataset.navigationProbe = 'preserved';
        });

        await page.locator('#sidebar a[href="/obywatele/"]').click();
        await expect(page).toHaveURL(/\/obywatele\/$/);
        await expect(page.locator('#citizens-search')).toBeVisible();

        const state = await page.evaluate(() => ({
            document: window.__wkNavigationProbe,
            button: document.getElementById('global-citizens-audio-mute')?.dataset.navigationProbe,
            joinButton: document.getElementById('global-citizens-audio-join')?.dataset.navigationProbe,
            htmx: window.htmx?.version,
        }));
        expect(state).toEqual({
            document: 'same-document',
            button: 'preserved',
            joinButton: 'preserved',
            htmx: '2.0.8',
        });
    });

    test('main navigation keeps module links on their own pages', async ({ page }) => {
        await page.addInitScript(() => {
            localStorage.setItem('wikikracja:prefs:board', JSON.stringify({ lastUrl: '/glosowania/proposition/' }));
            localStorage.setItem('wikikracja:prefs:glosowania', JSON.stringify({ lastUrl: '/bookkeeping/transaction/' }));
            localStorage.setItem('wikikracja:prefs:bookkeeping', JSON.stringify({ lastUrl: '/board/' }));
        });
        await page.goto('/');
        await waitForLayout(page);

        const documentsLink = page.locator('#sidebar a[data-prefs-link-scope="board"]');
        const votingsLink = page.locator('#sidebar a[data-prefs-link-scope="glosowania"]');
        const resourcesLink = page.locator('#sidebar a[href="/bookkeeping/resource/"]');

        await expect(documentsLink).toHaveAttribute('href', '/board/');
        await expect(votingsLink).toHaveAttribute('href', '/glosowania/proposition/');

        await documentsLink.click();
        await expect(page).toHaveURL(/\/board\/$/);

        await votingsLink.click();
        await expect(page).toHaveURL(/\/glosowania\/proposition\/$/);

        await resourcesLink.click();
        await expect(page).toHaveURL(/\/bookkeeping\/resource\/$/);
        await expect(page.locator('html')).toHaveAttribute('data-prefs-tab', 'resources');

        await expect(votingsLink).toHaveAttribute('href', '/glosowania/proposition/');
        await votingsLink.click();
        await expect(page).toHaveURL(/\/glosowania\/proposition\/$/);
    });

    test('boosted board tabs follow browser back and forward', async ({ page }) => {
        await page.goto('/board/');
        await waitForLayout(page);

        await page.locator('.tw-stepper-step[data-prefs-tab="group"]').click();
        await expect(page).toHaveURL(/\/board\/\?tab=group$/);
        await expect(page.locator('.tw-stepper-step-wrap.tw-active a')).toHaveAttribute('data-prefs-tab', 'group');

        await page.goBack();
        await expect(page).toHaveURL(/\/board\/$/);
        await expect(page.locator('.tw-stepper-step-wrap.tw-active a')).toHaveAttribute('data-prefs-tab', 'public');

        await page.goForward();
        await expect(page).toHaveURL(/\/board\/\?tab=group$/);
        await expect(page.locator('.tw-stepper-step-wrap.tw-active a')).toHaveAttribute('data-prefs-tab', 'group');
    });

    test('form page renders project form controls', async ({ page }) => {
        await page.goto('/glosowania/nowy/');
        await waitForLayout(page);

        const form = page.locator('form').first();
        await expect(form).toBeVisible();

        await expect(page.locator('#id_title')).toBeVisible();
        await expect(form.locator('button[type="submit"]')).toHaveCount(1);
    });

    test('modal opens and closes with a11y attributes', async ({ page }) => {
        await page.goto('/obywatele/settings/');
        await waitForLayout(page);

        const modal = page.locator('#deletionModal');
        await expect(modal).toHaveAttribute('aria-hidden', 'true');

        await page.locator('[data-tw-target="#deletionModal"]').click();
        await expect(modal).toHaveClass(/tw-show/);
        await expect(modal).toBeVisible();
        await expect(modal).toHaveAttribute('aria-hidden', 'false');

        // Give the modal show transition time to set _isShown = true.
        await page.waitForTimeout(350);

        const closeBtn = page.locator('#deletionModal [data-tw-dismiss="modal"]').first();
        await closeBtn.click();
        await expect(modal).not.toHaveClass(/tw-show/);
        await expect(modal).toHaveAttribute('aria-hidden', 'true');
    });

    test('category filter dropdown has correct a11y attributes', async ({ page }) => {
        await page.goto('/tasks/');
        await waitForLayout(page);

        const toggle = page.locator('#catFilterBtn');
        const panel = page.locator('#catFilterPanel');

        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await expect(panel).toHaveAttribute('hidden');

        await toggle.click();
        await expect(toggle).toHaveAttribute('aria-expanded', 'true');
        await expect(panel).not.toHaveAttribute('hidden');

        // Clicking outside the filter should close it.
        await page.mouse.click(10, 10);
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await expect(panel).toHaveAttribute('hidden');
    });
});

test.describe('mobile', () => {
    test.use({ viewport: MOBILE });

    test('sidebar can be toggled', async ({ page }) => {
        await page.goto('/');
        await waitForLayout(page);

        const sidebar = page.locator('#sidebar');
        const toggle = page.locator('#sidebar-toggle');

        const wasOpen = await sidebar.evaluate((el) => el.classList.contains('tw-sidebar-open'));

        await toggle.click();
        await page.waitForTimeout(200);
        const isOpen = await sidebar.evaluate((el) => el.classList.contains('tw-sidebar-open'));
        expect(isOpen).toBe(!wasOpen);

        if (!wasOpen) {
            await page.waitForTimeout(250);
            const mapBounds = await page.locator('#community-map').boundingBox();
            const mapIsUnderSidebar = await page.evaluate(({ x, y }) => {
                const sidebar = document.getElementById('sidebar');
                return sidebar.contains(document.elementFromPoint(x, y));
            }, { x: mapBounds.x + 10, y: mapBounds.y + 10 });
            expect(mapIsUnderSidebar).toBe(true);
        }

        await page.locator('#sidebar-close-btn, #sidebar-toggle').first().click();
        await page.waitForTimeout(200);
        const isOpenAgain = await sidebar.evaluate((el) => el.classList.contains('tw-sidebar-open'));
        expect(isOpenAgain).toBe(wasOpen);
    });

    test('dashboard renders in mobile viewport', async ({ page }) => {
        await page.goto('/');
        await waitForLayout(page);

        await expect(page.locator('.tw-main-content')).toBeVisible();
        await expect(page.locator('.tw-topbar')).toBeVisible();
    });

    test('full community map stays under the mobile sidebar', async ({ page }) => {
        await page.goto('/obywatele/mapa/');
        await waitForLayout(page);

        const map = page.locator('#community-map');
        await expect(map).toHaveClass(/leaflet-container/);
        const bounds = await map.boundingBox();

        await page.locator('#sidebar-toggle').click();
        await expect(page.locator('#sidebar')).toHaveClass(/tw-sidebar-open/);
        await page.waitForTimeout(250);

        const sidebarCoversMap = await page.evaluate(({ x, y }) => {
            const sidebar = document.getElementById('sidebar');
            return sidebar.contains(document.elementFromPoint(x, y));
        }, { x: bounds.x + 10, y: bounds.y + 10 });

        expect(sidebarCoversMap).toBe(true);
    });
});
