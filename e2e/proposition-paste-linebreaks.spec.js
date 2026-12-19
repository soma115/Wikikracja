// Weryfikacja regresji: paste tekstu z pustymi liniami w RichTextWidget formularza
// nie powinno produkować nadmiarowych <br> w wysyłanym HTML.
//
// Przed fix'em w richtext-core.js: paste "A\n\nB" generował hidden value "A<br><br><br>B"
// (browser auto-wrappował tekst w <div> bloki z filler <br>, a serializer dodawał drugi
// <br> dla bloku). Po fix'cie: "A<br><br>B" (jedno br = nowa linia, drugie = pusta linia).
//
// Testuje formularz ankiety (/ankiety/dodaj/), który używa RichTextWidget dla pola description.
const { test, expect } = require('@playwright/test');

async function pasteAndCheck(page, text, expected) {
    await page.goto('/ankiety/dodaj/');
    await page.waitForSelector('.tw-richtext-wrapper');

    const wrapper = page.locator('.tw-richtext-wrapper').filter({
        has: page.locator('input[type="hidden"][name="description"]'),
    });
    const editor = wrapper.locator('.tw-richtext-input');
    await editor.click();

    await editor.evaluate((el, value) => {
        const dt = new DataTransfer();
        dt.setData('text/plain', value);
        el.dispatchEvent(new ClipboardEvent('paste', {
            clipboardData: dt,
            bubbles: true,
            cancelable: true,
        }));
    }, text);

    const hiddenValue = await wrapper.locator('input[type="hidden"][name="description"]').inputValue();
    expect(hiddenValue).toBe(expected);
}

test('paste z pustymi liniami daje poprawne <br> w hidden input', async ({ page }) => {
    await pasteAndCheck(page, 'A\n\nB\nC', 'A<br><br>B<br>C');
});

test('paste z Windows line endings (CRLF) daje ten sam wynik co LF', async ({ page }) => {
    await pasteAndCheck(page, 'A\r\n\r\nB\r\nC', 'A<br><br>B<br>C');
});

// Regresja: RichTextWidget musi być zainicjalowany po nawigacji wewnątrz aplikacji.
// HTMX przy podmianie <body> wycina <head> odpowiedzi razem z zasobami form.media,
// więc skrypt widgetu musi być ładowany globalnie — inaczej edytor nigdy się nie
// inicjalizuje, ukryte input nie synchronizuje się i zmiana opisu nie zapisuje.
test('edycja opisu działania po nawigacji boost zapisuje zmianę', async ({ page }) => {
    await page.goto('/tasks/');
    const csrf = (await page.context().cookies()).find(cookie => cookie.name === 'csrftoken');
    const headers = { 'X-CSRFToken': csrf.value };
    const title = `E2E boost richtext ${Date.now()}`;
    const response = await page.request.post('/tasks/add/', {
        headers, maxRedirects: 0,
        form: { title, description: 'Opis początkowy', cost_estimate: '0', required_people: '1', requires_external_approval: 'false', success_criteria: title },
    });
    expect(response.status()).toBe(302);

    // Nawigacja wyłącznie kliknięciami w aplikacji — linki są boostowane przez HTMX,
    // więc <body> jest podmieniane bez pełnego przeładowania dokumentu.
    await page.reload();
    await page.locator('a[href^="/tasks/"]').filter({ hasText: title }).first().click();
    await page.waitForSelector('#task-specification-heading');
    await page.locator('a[href$="#task-specification-heading"]').click();
    await page.waitForSelector('.tw-richtext-input');

    const wrapper = page.locator('.tw-richtext-wrapper').filter({
        has: page.locator('input[type="hidden"][name="description"]'),
    });
    const editor = wrapper.locator('.tw-richtext-input');
    await editor.click();
    await page.keyboard.press('End');
    await page.keyboard.type(' ZMIANA-BOOST');

    // Kluczowa asercja zachowania: treść wpisana w edytorze trafia do ukrytego pola formularza.
    await page.waitForFunction(
        () => document.querySelector('input[type="hidden"][name="description"]').value.includes('ZMIANA-BOOST'),
        { timeout: 5000 },
    );

    await Promise.all([
        page.waitForURL(/\/tasks\/\d+\//, { timeout: 15000 }),
        page.locator('button[type="submit"]', { hasText: /zapisz|save/i }).first().click(),
    ]);
    await expect(page.locator('.tw-detail-section-text')).toContainText('ZMIANA-BOOST');
});
