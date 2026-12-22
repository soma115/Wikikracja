(function() {
    function initEventFormFrequency() {
        const frequencyField = document.getElementById('id_frequency');
        const ordinalFieldsRow = document.getElementById('ordinal-fields-row');

        if (!frequencyField || !ordinalFieldsRow || frequencyField.dataset.frequencyToggleInitialized === 'true') return;
        frequencyField.dataset.frequencyToggleInitialized = 'true';

        function toggleOrdinalFields() {
            ordinalFieldsRow.classList.toggle('tw-d-none', frequencyField.value !== 'monthly_ordinal');
        }

        // Initial state
        toggleOrdinalFields();

        // Listen for changes
        frequencyField.addEventListener('change', toggleOrdinalFields);
    }

    window.initEventFormFrequency = initEventFormFrequency;
    window.wkOnPageContent(initEventFormFrequency);
})();
