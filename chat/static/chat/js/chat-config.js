/*
 * Adapter from Django json_script payloads to the legacy window contracts used
 * by chat modules. This remains a classic script so hx-boost re-evaluates it
 * for every swapped page before the deferred chat modules start.
 */
(function () {
  var embeddedConfig = document.getElementById('ec-chat-message-max-length');
  if (embeddedConfig) {
    if (typeof window.SITE_SETTINGS === 'undefined') {
      window.SITE_SETTINGS = {
        messageMaxLength: window.readJsonScript('ec-chat-message-max-length'),
        uploadImageMaxSizeMb: window.readJsonScript('ec-chat-upload-max-size-mb'),
        uploadImageMaxSizeMessage: window.readJsonScript('ec-chat-upload-max-size-message'),
      };
    }
    if (typeof window.TRANSLATIONS === 'undefined') {
      window.TRANSLATIONS = window.readJsonScript('ec-chat-translations');
    }
    return;
  }

  window.SITE_SETTINGS = {
    messageMaxLength: window.readJsonScript('chat-message-max-length'),
    uploadImageMaxSizeMb: window.readJsonScript('chat-upload-max-size-mb'),
    uploadImageMaxSizeMessage: window.readJsonScript('chat-upload-max-size-message'),
  };
  window.TRANSLATIONS = window.readJsonScript('chat-translations');
})();
