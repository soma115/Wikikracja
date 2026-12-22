/* Transaction form: adjusts the amount step to the selected entity precision. */
(function () {
  function updateAmountStep() {
    var entityDecimalPlaces = window.readJsonScript('asset-decimal-places', {});
    var entitySelect = document.getElementById('id_entity');
    var amountInput = document.getElementById('id_amount');
    if (!entitySelect || !amountInput) return;
    var entityId = entitySelect.value;
    var dp = entityDecimalPlaces[entityId];
    if (dp === undefined) dp = 2;
    var step = dp === 0 ? '1' : ('0.' + '0'.repeat(dp - 1) + '1');
    amountInput.setAttribute('step', step);
  }

  document.addEventListener('change', function (event) {
    if (event.target && event.target.id === 'id_entity') updateAmountStep();
  });

  window.wkOnPageContent(updateAmountStep);
})();
