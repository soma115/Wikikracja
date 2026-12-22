/**
 * Extracted from app.js as an independent browser module.
 * Loaded once from base.html; public window.* contracts are preserved.
 */
// ============================================================
// File upload size validation
// ============================================================
window.initFileSizeValidation = function(root) {
    (root || document).querySelectorAll('input[type="file"][data-max-size-mb]').forEach(function(input) {
        if (input.dataset.fileSizeInitialized === 'true') return;
        input.dataset.fileSizeInitialized = 'true';
        input.addEventListener('change', function() {
            var maxSizeMb = parseInt(input.dataset.maxSizeMb, 10);
            var errorTemplate = input.dataset.maxSizeError || 'File is too large (max %s MB).';
            var maxSizeBytes = maxSizeMb * 1000000;
            var invalidFiles = [];
            for (var i = 0; i < input.files.length; i++) {
                if (input.files[i].size > maxSizeBytes) {
                    invalidFiles.push(input.files[i].name);
                }
            }
            if (invalidFiles.length > 0) {
                var message = errorTemplate.replace('%s', maxSizeMb);
                if (window.showToast) {
                    window.showToast(message);
                } else {
                    alert(message);
                }
                input.value = '';
                input.classList.add('is-invalid');
            } else {
                input.classList.remove('is-invalid');
            }
        });
    });
};
window.wkOnReady(function() { window.initFileSizeValidation(document); });
document.addEventListener('wk:page-content-loaded', function() {
    window.initFileSizeValidation(document);
});
