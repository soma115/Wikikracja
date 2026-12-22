document.addEventListener('click', function(event) {
    const chip = event.target.closest('.tw-category-chip');
    if (!chip) return;
    event.preventDefault();
    const category = chip.dataset.category;
    const url = new URL(window.location);
    if (url.searchParams.get('category') === category) {
        url.searchParams.delete('category');
    } else {
        url.searchParams.set('category', category);
    }
    window.wkNavigate(url.toString());
});
document.addEventListener('change', function(event) {
    const yearSelect = event.target.closest('#yearSelect');
    if (!yearSelect) return;
    const reportListUrl = yearSelect.dataset.reportListUrl;
    if (reportListUrl) {
        window.wkNavigate(reportListUrl + '?year=' + encodeURIComponent(yearSelect.value));
    }
});
