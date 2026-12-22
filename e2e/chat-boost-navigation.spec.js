// Ciągłość dokumentu przy nawigacji do/z czatu.
// /chat/ jest stroną boostowaną jak każda inna — dokument nie umiera,
// więc MediaStream (udostępnianie ekranu) i połączenie audio przetrwają
// przejście. Marker na window wykrywa pełne przeładowanie: reload go zabija.
const { test, expect } = require('@playwright/test');

// Na mobile sidebar jest schowany za hamburgerem — otwieramy go toggle'em.
async function clickSidebarLink(page, href) {
    const toggle = page.locator('#sidebar-toggle');
    if (await toggle.isVisible()) {
        await toggle.click();
        await page.waitForTimeout(300); // animacja slide-in sidebara
    }
    const link = page.locator(`#sidebar a[href="${href}"]`).first();
    await expect(link).toBeVisible();
    await link.click();
}

test.describe('chat — nawigacja boost bez przeładowania dokumentu', () => {
    test.beforeEach(async ({ page }) => {
        // django-browser-reload jest narzędziem wyłącznie deweloperskim i celowo
        // przeładowuje dokument po zmianie pliku. To zachowanie nie istnieje produkcyjnie,
        // a aplikacja nie używa SharedWorker — wyłączamy je, żeby ten spec testował
        // wyłącznie nawigację aplikacji, nie lokalny watcher plików.
        await page.addInitScript(() => {
            Object.defineProperty(window, 'SharedWorker', {
                value: undefined,
                configurable: true,
            });
        });
    });

    test('wejście na czat i wyjście z niego nie przeładowuje dokumentu', async ({ page }) => {
        await page.goto('/');
        await page.waitForSelector('#sidebar', { timeout: 10000 });

        // Marker żywotności dokumentu — pełne przeładowanie strony go unicestwia.
        await page.evaluate(() => { window.__docAliveMarker = 42; });

        // Wejście na czat klikając prawdziwy link w sidebarze (nie goto!).
        await clickSidebarLink(page, '/chat/');
        await page.waitForSelector('.tw-chat-rooms', { timeout: 10000 });

        expect(await page.evaluate(() => window.__docAliveMarker),
            'dokument umarł przy wejściu na czat — boost nie zadziałał').toBe(42);
        expect(page.url()).toContain('/chat/');

        // Czat zamontowany: lista pokoi renderuje się, moduł działa.
        await page.waitForSelector('.tw-room-link', { timeout: 10000 });

        // Wyjście z czatu linkiem sidebaru do innego modułu.
        await clickSidebarLink(page, '/');
        await page.waitForFunction(() => !document.querySelector('.tw-chat-rooms'), { timeout: 10000 });

        expect(await page.evaluate(() => window.__docAliveMarker),
            'dokument umarł przy wyjściu z czatu — boost nie zadziałał').toBe(42);
    });

    test('powrót na czat rejoinuje pokój bez przeładowania dokumentu', async ({ page }) => {
        // Start bezpośrednio na czacie z listą pokoi.
        await page.goto('/chat/?view=rooms');
        await page.waitForSelector('.tw-room-link', { timeout: 10000 });

        // Rozwiń kategorię Public i dołącz do pierwszego pokoju.
        const publicCategory = page.locator('.tw-chat-cat-btn[data-cat-content="cat-public"]');
        if (await publicCategory.count() && await publicCategory.getAttribute('aria-expanded') !== 'true') {
            await publicCategory.click();
            await page.waitForTimeout(400);
        }
        const roomLink = page.locator('.tw-room-link').first();
        await roomLink.click();
        // Join potwierdza pole wiadomości w treści pokoju.
        await page.waitForSelector('#message-input', { timeout: 10000 });

        await page.evaluate(() => { window.__docAliveMarker = 42; });

        // Wyjście i natychmiastowy powrót na czat czystym linkiem.
        await clickSidebarLink(page, '/');
        await page.waitForFunction(() => !document.querySelector('.tw-chat-rooms'), { timeout: 10000 });

        await clickSidebarLink(page, '/chat/');
        await page.waitForSelector('.tw-chat-rooms', { timeout: 10000 });

        expect(await page.evaluate(() => window.__docAliveMarker),
            'dokument umarł przy powrocie na czat').toBe(42);

        // Auto-join ostatnio używanego pokoju: input wiadomości wraca bez klikania.
        await page.waitForSelector('#message-input', { timeout: 10000 });
    });
});
