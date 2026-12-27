(function initializeCitizensListHelpers() {
    if (window.wkCitizensListHelpers) return;

    const normalizeSearchQuery = value => String(value ?? '').trim().toLowerCase();
    const matchesSearchText = (value, normalizedQuery) =>
        !normalizedQuery || String(value ?? '').toLowerCase().includes(normalizedQuery);

    window.wkCitizensListHelpers = Object.freeze({
        normalizeSearchQuery,
        matchesSearchText,
    });
})();
