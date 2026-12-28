/**
 * @jest-environment jsdom
 */

require('../dom-utils.js');

describe('copy link action', () => {
  afterEach(() => {
    document.body.innerHTML = '';
    delete window.showToast;
    delete navigator.clipboard;
  });

  test('copies the configured URL and reports success', async () => {
    const writeText = jest.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
    window.showToast = jest.fn();
    document.body.innerHTML = '<button data-tw-copy-link data-copy-url="/board/42/" data-copy-success="Copied" data-copy-failure="Failed"></button>';

    document.querySelector('button').dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, button: 0 }));
    await new Promise(resolve => setTimeout(resolve, 0));

    expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/board/42/`);
    expect(window.showToast).toHaveBeenCalledWith('Copied');
  });
});

describe('wkOnReady', () => {
  afterEach(() => {
    delete document.readyState;
  });

  test('calls DOMContentLoaded callbacks without the event as an argument', () => {
    Object.defineProperty(document, 'readyState', { configurable: true, value: 'loading' });
    const callback = jest.fn();

    window.wkOnReady(callback);
    document.dispatchEvent(new Event('DOMContentLoaded'));

    expect(callback).toHaveBeenCalledTimes(1);
    expect(callback.mock.calls[0]).toHaveLength(0);
  });
});


describe('wkOnPageContent', () => {
  test('runs for the current page and after boosted content loads', () => {
    Object.defineProperty(document, 'readyState', { configurable: true, value: 'complete' });
    const callback = jest.fn();

    window.wkOnPageContent(callback);
    document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));

    expect(callback).toHaveBeenCalledTimes(2);
    delete document.readyState;
  });
});

describe('submit-once button', () => {
  test('submits through requestSubmit so form submit handlers run', () => {
    document.body.innerHTML = '<form><button type="submit" data-tw-submit-once>Save</button></form>';
    const form = document.querySelector('form');
    const button = form.querySelector('button');
    const submitHandler = jest.fn();
    form.addEventListener('submit', event => {
      event.preventDefault();
      submitHandler();
    });

    button.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, button: 0 }));

    expect(submitHandler).toHaveBeenCalledTimes(1);
    expect(button.disabled).toBe(true);
  });
});


describe('native confirm action', () => {
  afterEach(() => {
    delete window.confirm;
    document.body.innerHTML = '';
  });

  test('cancels activation when confirm returns false', () => {
    document.body.innerHTML = '<form><button type="submit" data-tw-native-confirm="Sure?" type="button">Remove</button></form>';
    window.confirm = jest.fn(() => false);
    const event = new MouseEvent('click', { bubbles: true, cancelable: true, button: 0 });

    document.querySelector('button').dispatchEvent(event);

    expect(window.confirm).toHaveBeenCalledWith('Sure?');
    expect(event.defaultPrevented).toBe(true);
  });

  test('allows activation when confirm returns true', () => {
    document.body.innerHTML = '<form><button type="submit" data-tw-native-confirm="Sure?" type="button">Remove</button></form>';
    window.confirm = jest.fn(() => true);
    const event = new MouseEvent('click', { bubbles: true, cancelable: true, button: 0 });

    document.querySelector('button').dispatchEvent(event);

    expect(event.defaultPrevented).toBe(false);
  });
});

describe('vote submit state', () => {
  beforeEach(() => {
    document.body.innerHTML = `
      <form data-vote-submit>
        <button type="submit" name="tak" value="1">Yes</button>
        <button type="submit" name="nie" value="1">No</button>
        <span class="tw-hidden" data-vote-submit-status></span>
      </form>
    `;
  });

  test('opens a confirmation modal for the selected vote', () => {
    const form = document.querySelector('form');
    const yesButton = form.querySelector('[name="tak"]');
    form.dataset.voteConfirmTitle = 'Confirm your vote';
    form.dataset.voteConfirmCancel = 'Cancel';
    yesButton.dataset.voteConfirmMessage = 'Are you sure you want to vote Yes?';
    yesButton.dataset.voteConfirmAction = 'Vote Yes';
    form.requestSubmit = jest.fn();
    window.TwModal = { confirm: jest.fn() };
    const event = new Event('submit', { bubbles: true, cancelable: true });
    Object.defineProperty(event, 'submitter', { value: yesButton });

    form.dispatchEvent(event);

    expect(event.defaultPrevented).toBe(true);
    expect(window.TwModal.confirm).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Confirm your vote',
      message: 'Are you sure you want to vote Yes?',
      confirmLabel: 'Vote Yes',
      cancelLabel: 'Cancel',
    }));
    window.TwModal.confirm.mock.calls[0][0].onConfirm();
    expect(form.requestSubmit).toHaveBeenCalledWith(yesButton);
  });

  test('disables both vote buttons and shows the saving status', () => {
    const form = document.querySelector('form');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

    expect(form.getAttribute('aria-busy')).toBe('true');
    expect(form.dataset.submitting).toBe('true');
    expect(form.querySelector('[name="tak"]').disabled).toBe(true);
    expect(form.querySelector('[name="nie"]').disabled).toBe(true);
    expect(form.querySelector('[data-vote-submit-status]').classList.contains('tw-hidden')).toBe(false);
  });

  test('preserves the confirmed vote value while disabling the buttons', () => {
    const form = document.querySelector('form');
    const yesButton = form.querySelector('[name="tak"]');
    form.dataset.confirmed = 'true';
    const event = new Event('submit', { bubbles: true, cancelable: true });
    Object.defineProperty(event, 'submitter', { value: yesButton });

    form.dispatchEvent(event);

    expect(yesButton.disabled).toBe(true);
    expect(form.querySelector('[name="nie"]').disabled).toBe(true);
    expect(form.querySelector('[data-vote-submit-value]').value).toBe('1');
    expect(new FormData(form).get('tak')).toBe('1');
  });

  test('prevents a second submit while the first one is pending', () => {
    const form = document.querySelector('form');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    const secondSubmit = new Event('submit', { bubbles: true, cancelable: true });

    form.dispatchEvent(secondSubmit);

    expect(secondSubmit.defaultPrevented).toBe(true);
  });

  test('restores the form after returning through the browser cache', () => {
    const form = document.querySelector('form');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    window.dispatchEvent(new Event('pageshow'));

    expect(form.dataset.submitting).toBe('false');
    expect(form.hasAttribute('aria-busy')).toBe(false);
    expect(form.querySelector('[name="tak"]').disabled).toBe(false);
    expect(form.querySelector('[name="nie"]').disabled).toBe(false);
    expect(form.querySelector('[data-vote-submit-status]').classList.contains('tw-hidden')).toBe(true);
  });
});

describe('autosubmit controls', () => {
  test('submits the form of the control on change and disables it', () => {
    document.body.innerHTML = '<form><input type="checkbox" data-tw-autosubmit></form>';
    const form = document.querySelector('form');
    const checkbox = form.querySelector('input');
    form.requestSubmit = jest.fn();

    checkbox.dispatchEvent(new Event('change', { bubbles: true }));

    expect(form.requestSubmit).toHaveBeenCalledTimes(1);
    expect(checkbox.disabled).toBe(true);
  });

  test('ignores changes on elements without the attribute', () => {
    document.body.innerHTML = '<form><input type="checkbox"></form>';
    const form = document.querySelector('form');
    form.requestSubmit = jest.fn();

    form.querySelector('input').dispatchEvent(new Event('change', { bubbles: true }));

    expect(form.requestSubmit).not.toHaveBeenCalled();
  });
});

describe('vote submit confirmation extras', () => {
  test('passes item title and irreversible flag through to the modal', () => {
    document.body.innerHTML = `
      <form data-vote-submit>
        <button type="submit">Delete</button>
      </form>
    `;
    const form = document.querySelector('form');
    const button = form.querySelector('button');
    form.dataset.voteConfirmTitle = 'Delete task';
    form.dataset.voteConfirmCancel = 'Cancel';
    form.dataset.voteConfirmItemLabel = 'Item';
    button.dataset.voteConfirmMessage = 'Are you sure?';
    button.dataset.voteConfirmAction = 'Yes, delete';
    button.dataset.voteConfirmItemTitle = 'Some title';
    button.dataset.voteConfirmIrreversible = '';
    const confirmCalls = [];
    window.TwModal = { confirm: (options) => confirmCalls.push(options) };
    const submitEvent = new Event('submit', { bubbles: true, cancelable: true });
    Object.defineProperty(submitEvent, 'submitter', { value: button });

    form.dispatchEvent(submitEvent);

    expect(submitEvent.defaultPrevented).toBe(true);
    expect(confirmCalls).toHaveLength(1);
    expect(confirmCalls[0].itemTitle).toBe('Some title');
    expect(confirmCalls[0].itemTitleLabel).toBe('Item');
    expect(confirmCalls[0].irreversible).toBe(true);
    expect(confirmCalls[0].irreversibleLabel).toBeUndefined();
    delete window.TwModal;
  });
});
