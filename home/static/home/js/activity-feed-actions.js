function postActivityAction(url, contentType, objectId) {
    return window.apiFetch(url, {
        method: 'POST',
        body: new URLSearchParams({content_type: contentType, object_id: objectId}),
    });
}

// Aktualizuje licznik "(n)" w toolbarze filtrów; ukrywa badge przy 0.
function updateCountBadge(selector, delta) {
    var counter = document.querySelector(selector);
    if (!counter) return;
    var current = parseInt(counter.textContent.replace(/[()]/g, ''), 10) || 0;
    var next = Math.max(0, current + delta);
    if (next === 0) {
        counter.textContent = '';
        counter.classList.add('tw-d-none');
    } else {
        counter.textContent = '(' + next + ')';
        counter.classList.remove('tw-d-none');
    }
}

async function toggleActivityRead(button, feed) {
    const row = button.closest('.tw-feed-row');
    const { contentType, objectId } = row.dataset;
    const read = button.dataset.isRead !== 'true';
    const url = read ? feed.dataset.activityReadUrl : feed.dataset.activityUnreadUrl;
    const response = await postActivityAction(url, contentType, objectId);
    if (!(await response.json()).success || !button.isConnected) return;

    button.dataset.isRead = String(read);
    const label = read ? button.dataset.markUnreadTitle : button.dataset.markReadTitle;
    button.title = label;
    button.setAttribute('aria-label', label);
    const icon = button.querySelector('i');
    icon.classList.toggle('fa-eye', !read);
    icon.classList.toggle('fa-eye-slash', read);
    row.classList.toggle('tw-unread-row', !read);
    row.querySelector('.tw-feed-title').classList.toggle('tw-font-semibold', !read);
    row.querySelector('.tw-chat-message-count')?.classList.toggle('tw-d-none', read);
    if (read && feed.hasAttribute('data-filter-unread')) {
        window.wkNavigate(window.location.href);
    } else {
        updateCountBadge('#unread-count-badge', read ? -1 : 1);
    }
}

async function toggleActivityBookmark(button, feed) {
    const { bookmarkContentType, bookmarkObjectId } = button.dataset;
    const response = await postActivityAction(feed.dataset.activityBookmarkUrl, bookmarkContentType, bookmarkObjectId);
    const data = await response.json();
    if (!data.success || !button.isConnected) return;

    const bookmarked = data.is_bookmarked;
    button.dataset.isBookmarked = String(bookmarked);
    const label = bookmarked ? button.dataset.removeTitle : button.dataset.addTitle;
    button.title = label;
    button.setAttribute('aria-label', label);
    const icon = button.querySelector('i');
    icon.classList.toggle('fas', bookmarked);
    icon.classList.toggle('far', !bookmarked);
    if (feed.hasAttribute('data-filter-bookmarks')) {
        window.wkNavigate(window.location.href);
    } else {
        updateCountBadge('#bookmark-count-badge', bookmarked ? 1 : -1);
    }
}

document.addEventListener('click', function(event) {
    if (event.defaultPrevented || event.button !== 0) return;
    const control = event.target.closest?.('a[data-activity-open], button.tw-feed-toggle');
    const feed = control?.closest('[data-activity-read-url]');
    if (!feed) return;

    if (control.matches('a')) {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        const { contentType, objectId } = control.closest('[data-content-type][data-object-id]').dataset;
        event.preventDefault();
        // Mark read before leaving, but still open the link if the request fails.
        postActivityAction(feed.dataset.activityReadUrl, contentType, objectId)
            .catch(err => console.error('mark_as_read failed:', err))
            .finally(() => {
                if (control.isConnected) window.wkNavigate(control.href);
            });
        return;
    }

    const toggle = control.dataset.action === 'read' ? toggleActivityRead : toggleActivityBookmark;
    toggle(control, feed).catch(err => console.error('Activity toggle failed:', err));
});
