window.initExclusiveInputs = function (root) {
    (root || document).querySelectorAll('[data-exclusive-group]').forEach(function (input) {
        if (input.dataset.exclusiveGroupInitialized === 'true') return;
        input.dataset.exclusiveGroupInitialized = 'true';
        input.addEventListener('change', function () {
            if (!input.checked) return;
            var group = input.dataset.exclusiveGroup;
            document.querySelectorAll('[data-exclusive-group]').forEach(function (other) {
                if (other !== input && other.dataset.exclusiveGroup === group && !other.disabled) other.checked = false;
            });
        });
    });
};

window.wkOnReady(window.initExclusiveInputs);
