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

});

for (const [module, listPath, categoryApi] of [
    ['Documents', '/board/', '/board/api/categories/'],
    ['Activities', '/tasks/', '/tasks/api/categories/'],
    ['Transactions', '/bookkeeping/transaction/', '/bookkeeping/category/api/'],
]) {
    test(`${module}: category filters apply together, clear, and restore on Back`, async ({ page, isMobile }) => {
        const prefix = `E2E filter ${Date.now()}`;
        const taskList = module === 'Activities';
        const transactionList = module === 'Transactions';
        const startQuery = new URLSearchParams({ q: prefix, sort: 'date', order: 'asc' });
        if (taskList) startQuery.set('tab', 'mine');
        const transactionFilters = { type: 'I', date_from: '2026-01-01', date_to: '2026-12-31' };
        if (transactionList) {
            for (const [name, value] of Object.entries(transactionFilters)) startQuery.set(name, value);
        }
        const listUrl = `${listPath}?${startQuery}`;
        await page.goto(listUrl);
        await waitForLayout(page);
        await dismissNotificationBanner(page);

        const csrf = (await page.context().cookies()).find(cookie => cookie.name === 'csrftoken');
        const headers = { 'X-CSRFToken': csrf.value };
        const categories = [];
        for (const suffix of ['A', 'B']) {
            const response = await page.request.post(categoryApi, { headers, form: { name: `${prefix} ${suffix}` } });
            await expect(response).toBeOK();
            categories.push(await response.json());
        }

        const includedTitle = `${prefix} included`;
        const excludedTitle = `${prefix} excluded`;
        if (taskList) {
            for (const [title, category] of [[includedTitle, categories[0].id], [excludedTitle, '']]) {
                const response = await page.request.post('/tasks/add/', {
                    headers, maxRedirects: 0,
                    form: { title, category, description: title, cost_estimate: '0', required_people: '1', requires_external_approval: 'false', success_criteria: title },
                });
                expect(response.status()).toBe(302);
            }
        }

        await page.reload();
        await dismissNotificationBanner(page);
        const toggle = page.locator('#catFilterBtn');
        const panel = page.locator('#catFilterPanel');
        const checkbox = name => panel.getByRole('checkbox', { name, exact: true });
        const mineCount = page.locator('.tw-stepper-step-wrap.tw-active .tw-stepper-step-count');
        if (taskList) await expect(mineCount).toHaveText('2');

        await expect(toggle).toHaveAttribute('aria-controls', 'catFilterPanel');
        await expect(panel).toBeHidden();
        await toggle.click();
        await expect(toggle).toHaveAttribute('aria-expanded', 'true');
        await expect(panel).toBeVisible();
        await page.keyboard.press('Escape');
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await expect(panel).toBeHidden();
        await toggle.click();

        for (const category of categories) await checkbox(category.name).check();
        await expect(page).toHaveURL(url => url.search === `?${startQuery}`);
        await page.evaluate(() => { window.categoryFilterTestLoaded = true; });
        await panel.getByRole('button', { name: /Apply filters|Zastosuj filtry/ }).click();
        const keys = categories.map(category => String(taskList ? category.slug : category.id));
        const hasBoth = url => url.pathname === listPath
            && keys.every(key => url.searchParams.getAll('category').includes(key))
            && url.searchParams.get('q') === prefix
            && url.searchParams.get('order') === 'asc';
        await expect(page).toHaveURL(hasBoth);
        await expect(toggle).toHaveText(/[(]2[)]/);
        expect(await page.evaluate(() => window.categoryFilterTestLoaded)).toBe(true);

        if (taskList) {
            await expect(mineCount).toHaveText('1');
            await expect(page.getByText(excludedTitle, { exact: true })).toHaveCount(0);
            const detailLink = page.getByRole('link', { name: includedTitle, exact: true });
            const isFilteredDetail = url => /^\/tasks\/\d+\/$/.test(url.pathname)
                && keys.every(key => url.searchParams.getAll('category').includes(key));
            await page.locator('.tw-view-toggle-btn[data-view="grid"]').click();
            const taskCard = page.locator('.tw-content-card').filter({ has: detailLink });
            await taskCard.locator('.tw-task-section-text').getByText(includedTitle, { exact: true }).click();
            await expect(page).toHaveURL(hasBoth);

            if (isMobile) {
                await detailLink.click();
            } else {
                for (const options of [{ modifiers: ['ControlOrMeta'] }, { button: 'middle' }]) {
                    const [tab] = await Promise.all([page.context().waitForEvent('page'), detailLink.click(options)]);
                    await expect(tab).toHaveURL(isFilteredDetail);
                    await tab.close();
                    await expect(page).toHaveURL(hasBoth);
                }
                await detailLink.press('Enter');
            }
            await expect(page).toHaveURL(isFilteredDetail);
            expect(await page.evaluate(() => window.categoryFilterTestLoaded)).toBe(true);
            await page.goBack();
            await expect(page).toHaveURL(hasBoth);

            await page.locator('.tw-tasks-stepper a[href*="tab=awaiting"]').click();
            await expect(page).toHaveURL(url => hasBoth(url) && url.searchParams.get('tab') === 'awaiting');
            await page.goBack();
            await expect(page).toHaveURL(url => hasBoth(url) && url.searchParams.get('tab') === 'mine');
        }

        await expect(panel).toBeHidden();
        await toggle.click();
        for (const category of categories) await expect(checkbox(category.name)).toBeChecked();

        await panel.getByRole('link', { name: /Clear|Wyczyść/ }).click();
        await expect(page).toHaveURL(url => url.pathname === listPath && !url.searchParams.has('category') && url.searchParams.get('q') === prefix);
        await expect(toggle).not.toHaveText(/[(]2[)]/);
        if (taskList) await expect(mineCount).toHaveText('2');

        await page.goBack();
        await expect(page).toHaveURL(hasBoth);
        await expect(panel).toBeHidden();
        await toggle.click();
        for (const category of categories) await expect(checkbox(category.name)).toBeChecked();

        if (module === 'Documents') {
            await page.goto(`${listPath}?category=${keys[0]}`);
            await dismissNotificationBanner(page);
            await toggle.click();
            await panel.getByRole('link', { name: /Clear|Wyczyść/ }).click();
            await expect(page).toHaveURL(url => url.pathname === listPath && !url.search);
            await expect(page.locator('[data-prefs-link-scope="board"]')).toHaveAttribute('href', listPath);
        }
        if (transactionList) {
            await page.keyboard.press('Escape');
            const search = page.locator('#transaction-search');
            const newQuery = `${prefix} & fee`;
            await search.fill(newQuery);
            await search.press('Enter');
            const hasFilters = url => url.pathname === listPath && url.searchParams.get('q') === newQuery
                && keys.every(key => url.searchParams.getAll('category').includes(key))
                && Object.entries(transactionFilters).every(([name, value]) => url.searchParams.get(name) === value);
            await expect(page).toHaveURL(url => hasFilters(url) && url.searchParams.get('order') === 'asc');

            await page.locator('[data-sort-state="asc"]').click();
            await expect(page).toHaveURL(url => hasFilters(url) && url.searchParams.get('order') === 'desc');
            await page.locator('[data-sort-state="desc"]').click();
            await expect(page).toHaveURL(url => hasFilters(url) && url.searchParams.get('sort') === 'none' && !url.searchParams.has('order'));
        }
    });
}

test('Events: month navigation keeps one server-rendered state and follows Back', async ({ page, isMobile }) => {
    const now = new Date();
    const previous = new Date(now.getFullYear(), now.getMonth() - 1, 1);
    const pad = value => String(value).padStart(2, '0');
    const currentMonth = `${now.getFullYear()}-${pad(now.getMonth() + 1)}`;
    const previousMonth = `${previous.getFullYear()}-${pad(previous.getMonth() + 1)}`;
    const eventDay = `${previousMonth}-${isMobile ? '15' : '16'}`;
    const title = `E2E calendar event ${Date.now()}`;

    await page.goto(`/events/?month=${currentMonth}`);
    await waitForLayout(page);
    const csrf = (await page.context().cookies()).find(cookie => cookie.name === 'csrftoken');
    const created = await page.request.post('/events/create/', {
        headers: { 'X-CSRFToken': csrf.value },
        maxRedirects: 0,
        form: {
            title,
            description: '',
            link: '',
            place: '',
            start_date: `${eventDay}T12:00`,
            end_date: '',
            frequency: 'once',
            ordinal: '',
            weekday: '',
            is_active: 'on',
            is_public: 'on',
        },
    });
    expect(created.status()).toBe(302);

    const partialRequests = [];
    const recordPartialRequests = request => {
        const path = new URL(request.url()).pathname;
        if (path === '/events/agenda/' || path === '/events/calendar/') partialRequests.push(path);
    };
    page.on('request', recordPartialRequests);

    const agenda = page.locator('.tw-events-agenda');
    const grid = page.locator('[data-view-only="grid"]');
    const eventGridItem = grid.locator(`[data-date="${eventDay}"]`).filter({ hasText: title });
    const navigationLinks = page.locator('#events-calendar .tw-cal-toolbar-nav a.tw-cal-nav');
    await expect(page.locator('#events-calendar')).toHaveAttribute('data-month', currentMonth);
    await expect(navigationLinks).toHaveCount(3);
    await expect(agenda).not.toContainText(title);
    await expect(grid).not.toContainText(title);
    await page.evaluate(() => { window.__eventsNavigationProbe = true; });

    await navigationLinks.nth(0).click();
    await expect(page).toHaveURL(url => url.pathname === '/events/' && url.searchParams.get('month') === previousMonth);
    await expect(page.locator('#events-calendar')).toHaveAttribute('data-month', previousMonth);
    await expect(agenda).toContainText(title);
    await expect(grid).toContainText(title);
    expect(await page.evaluate(() => window.__eventsNavigationProbe)).toBe(true);
    expect(partialRequests).toEqual([]);

    const dayLink = page.locator(`#events-calendar [data-day="${eventDay}"]`);
    if (!isMobile) {
        for (const options of [{ modifiers: ['ControlOrMeta'] }, { button: 'middle' }]) {
            const [tab, response] = await Promise.all([
                page.context().waitForEvent('page'),
                page.context().waitForEvent('response', response =>
                    response.request().isNavigationRequest()
                    && new URL(response.url()).pathname === '/events/'
                    && new URL(response.url()).searchParams.get('month') === previousMonth),
                dayLink.click(options),
            ]);
            expect(response.ok()).toBe(true);
            await tab.close();
            await expect(page).toHaveURL(url => url.searchParams.get('month') === previousMonth && !url.hash);
        }
    }

    await dayLink.click();
    await expect(page).toHaveURL(url => url.searchParams.get('month') === previousMonth && url.hash === `#day-${eventDay}`);
    await expect(page.locator('.tw-agenda-day:not(.tw-d-none)')).toHaveCount(1);
    await expect(eventGridItem).toHaveCount(1);
    await expect(eventGridItem).not.toHaveClass(/tw-d-none/);

    await navigationLinks.nth(1).click();
    await expect(page).toHaveURL(url => url.pathname === '/events/' && url.searchParams.get('month') === currentMonth && !url.hash);
    await expect(agenda).not.toContainText(title);
    await expect(grid).not.toContainText(title);

    await page.goBack();
    await expect(page).toHaveURL(url => url.searchParams.get('month') === previousMonth && url.hash === `#day-${eventDay}`);
    await expect(page.locator('.tw-agenda-day:not(.tw-d-none)')).toHaveCount(1);
    await expect(eventGridItem).toHaveCount(1);
    await expect(eventGridItem).not.toHaveClass(/tw-d-none/);

    const selectedYear = previous.getFullYear();
    const targetMonth = `${selectedYear + 1}-${pad(previous.getMonth() + 1)}`;
    await page.locator('.tw-cal-year-select').selectOption(targetMonth);
    await expect(page).toHaveURL(url => url.pathname === '/events/' && url.searchParams.get('month') === targetMonth);
    await expect(page.locator('#events-calendar')).toHaveAttribute('data-month', targetMonth);
    expect(await page.evaluate(() => window.__eventsNavigationProbe)).toBe(true);
    expect(partialRequests).toEqual([]);

    await page.goto(`/events/?month=${currentMonth}#day-${eventDay}`);
    await expect(page).toHaveURL(url => url.searchParams.get('month') === previousMonth && url.hash === `#day-${eventDay}`);
    await expect(page.locator('.tw-agenda-day:not(.tw-d-none)')).toHaveCount(1);
    await expect(eventGridItem).toHaveCount(1);
    await expect(eventGridItem).not.toHaveClass(/tw-d-none/);
});

test('Activity links and keyboard actions keep read and bookmark state in sync', async ({ page, isMobile }) => {
    await page.goto('/aktywnosc/');
    const csrf = (await page.context().cookies()).find(cookie => cookie.name === 'csrftoken');
    const title = `E2E activity link ${Date.now()}`;
    const created = await page.request.post('/board/create/', {
        headers: { 'X-CSRFToken': csrf.value },
        maxRedirects: 0,
        form: { title, text: title, visibility: 'group' },
    });
    expect(created.status()).toBe(302);
    const detailPath = new URL(created.headers().location, page.url()).pathname;

    await page.goto('/aktywnosc/?filtered=1&type=post&unread=1');
    await dismissNotificationBanner(page);
    const link = page.getByRole('link', { name: title, exact: true });
    const row = page.locator('.tw-feed-row').filter({ has: link });
    const read = row.locator('button[data-action="read"]');
    const bookmark = row.locator('button[data-action="bookmark"]');
    const unreadCount = page.locator('#unread-count-badge');
    const bookmarkCount = page.locator('#bookmark-count-badge');
    const badgeNumber = async badge => Number((await badge.textContent()).replace(/\D/g, ''));
    const badgeText = count => count ? `(${count})` : '';
    await expect(read).toHaveAttribute('data-is-read', 'false');
    const initialUnread = await badgeNumber(unreadCount);

    if (!isMobile) {
        const markReadRequests = [];
        const record = request => {
            if (request.method() === 'POST' && new URL(request.url()).pathname === '/mark-as-read/') markReadRequests.push(request);
        };
        page.on('request', record);
        for (const options of [{ modifiers: ['ControlOrMeta'] }, { button: 'middle' }]) {
            const [tab, response] = await Promise.all([
                page.context().waitForEvent('page'),
                page.context().waitForEvent('response', response =>
                    response.request().isNavigationRequest() && new URL(response.url()).pathname === detailPath),
                link.click(options),
            ]);
            expect(response.ok()).toBe(true);
            await tab.close();
            await expect(page).toHaveURL(url => url.pathname === '/aktywnosc/' && url.searchParams.get('unread') === '1');
        }
        expect(markReadRequests).toHaveLength(0);
        page.off('request', record);
    }
    await read.press('Space');
    await expect(row).toHaveCount(0);
    await expect(unreadCount).toHaveText(badgeText(initialUnread - 1));
    await expect(page).toHaveURL(url => url.searchParams.get('unread') === '1');

    await page.locator('.tw-filter-btn-unread').click();
    await expect(read).toHaveAttribute('data-is-read', 'true');
    await read.press('Enter');
    await expect(read).toHaveAttribute('data-is-read', 'false');
    await expect(unreadCount).toHaveText(badgeText(initialUnread));
    const initialBookmarks = await badgeNumber(bookmarkCount);
    await bookmark.press('Enter');
    await expect(bookmark).toHaveAttribute('data-is-bookmarked', 'true');
    await expect(bookmarkCount).toHaveText(badgeText(initialBookmarks + 1));

    await page.locator('a.tw-sort-btn').filter({ has: bookmarkCount }).click();
    await expect(page).toHaveURL(url => url.searchParams.get('bookmarks') === '1');
    await bookmark.press('Space');
    await expect(row).toHaveCount(0);
    await expect(bookmarkCount).toHaveText(badgeText(initialBookmarks));

    await page.goto('/');
    await dismissNotificationBanner(page);
    const dashboardLink = page.locator('#activity-feed-body').getByRole('link', { name: title, exact: true });
    await page.evaluate(() => { window.__activityLinkDocument = true; });
    const [marked] = await Promise.all([
        page.waitForResponse(response => response.request().method() === 'POST' && new URL(response.url()).pathname === '/mark-as-read/'),
        dashboardLink.click(),
    ]);
    expect((await marked.json()).success).toBe(true);
    await expect(page).toHaveURL(url => url.pathname === detailPath);
    expect(await page.evaluate(() => window.__activityLinkDocument)).toBe(true);
});

test('Transactions: the category manager adds, renames, and deletes categories', async ({ page }) => {
    await page.goto('/bookkeeping/category/create/');
    await expect(page).toHaveURL(/\/bookkeeping\/category\/$/);
    await dismissNotificationBanner(page);
    await page.locator('#manageCategoriesButton').click();

    const modal = page.locator('#manageCategoriesModal');
    await expect(modal).toBeVisible();
    const name = `E2E category manager ${Date.now()}`;
    const renamed = `${name} edited`;
    await modal.locator('#catMgrNewName').fill(name);
    await modal.locator('#catMgrAddBtn').click();
    const id = await modal.locator('.tw-cat-mgr-row').filter({ hasText: name }).getAttribute('data-id');
    const row = modal.locator(`.tw-cat-mgr-row[data-id="${id}"]`);
    await row.getByRole('button', { name: /^(Edit|Edytuj)$/ }).click();
    await row.locator('input').first().fill(renamed);
    await row.locator('.tw-cat-mgr-btn--save').click();
    await expect(row.locator('.tw-cat-mgr-name')).toHaveText(renamed);

    await row.getByRole('button', { name: /^(Delete|Usuń)$/ }).click();
    await expect(page.locator('[data-confirm-item-title]')).toContainText(renamed);
    await page.locator('[data-tw-confirm-action]').click();
    await expect(row).toHaveCount(0);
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
