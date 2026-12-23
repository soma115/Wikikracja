// Meetings E2E: strona modułu renderuje temat, kontrolki i embedded chat,
// a kontrolki mediów nie występują już w topbarze poza modułem.
const { test, expect } = require('@playwright/test');

test.describe('meetings — strona modułu', () => {
    test('strona renderuje temat, kontrolki spotkania i embedded chat', async ({ page }) => {
        await page.goto('/meetings/');
        await page.waitForSelector('[data-meetings-page]', { timeout: 10000 });

        // Karta aktualnego tematu i lista kandydatów są obecne.
        await expect(page.locator('[data-meeting-topic-card]')).toBeVisible();

        // Kontrolki mediów żyją w module Meetings.
        await expect(page.locator('[data-transcription-toggle]')).toBeAttached();
        await expect(page.locator('[data-citizens-screen-share-indicator]')).toBeAttached();

        // Panel uczestników rozmowy głosowej jest obecny; bez rozmowy pokazuje stan pusty.
        await expect(page.locator('[data-meeting-participants-card]')).toBeVisible();
        await expect(page.locator('[data-meeting-participants-empty]')).toBeVisible();

        // Embedded chat spotkania łączy się z pokojem systemowym (albo pokój nie
        // istnieje jeszcze na świeżej instancji — wtedy sekcji nie ma).
        const embedded = page.locator('.tw-embedded-chat');
        if (await embedded.count() > 0) {
            await expect(embedded.first()).toBeAttached();
        }
    });

    test('topbar poza Meetings nie ma kontrolek transkrypcji ani ekranu', async ({ page }) => {
        await page.goto('/');
        await page.waitForSelector('#sidebar', { timeout: 10000 });

        // Głośnik i mikrofon zostają w topbarze…
        await expect(page.locator('#global-citizens-audio-join')).toBeAttached();
        await expect(page.locator('#global-citizens-audio-mute')).toBeAttached();

        // …ale transkrypcja i udostępnianie ekranu już nie.
        await expect(page.locator('.tw-topbar [data-transcription-toggle]')).toHaveCount(0);
        await expect(page.locator('.tw-topbar [data-citizens-screen-share]')).toHaveCount(0);
        await expect(page.locator('.tw-topbar [data-citizens-screen-share-indicator]')).toHaveCount(0);
    });

    test('nawigacja boost do/z Meetings nie przeładowuje dokumentu', async ({ page }) => {
        await page.addInitScript(() => {
            Object.defineProperty(window, 'SharedWorker', { value: undefined, configurable: true });
        });
        await page.goto('/');
        await page.waitForSelector('#sidebar', { timeout: 10000 });
        await page.evaluate(() => { window.__docAliveMarker = 42; });

        const toggle = page.locator('#sidebar-toggle');
        if (await toggle.isVisible()) {
            await toggle.click();
            await page.waitForTimeout(300);
        }
        const link = page.locator('#sidebar a[href="/meetings/"]').first();
        await expect(link).toBeVisible();
        await link.click();
        await page.waitForSelector('[data-meetings-page]', { timeout: 10000 });

        expect(await page.evaluate(() => window.__docAliveMarker),
            'dokument umarł przy wejściu na Meetings — boost nie zadziałał').toBe(42);
        expect(page.url()).toContain('/meetings/');
    });
});
