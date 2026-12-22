// Toggle .expandable blocks — clicking the wrapper toggles open/close
// (only when overflow is detected and no text is selected).
function hasSelectedTextInside(container) {
    const selection = window.getSelection?.();
    if (!selection || selection.rangeCount === 0 || selection.isCollapsed) return false;
    if (!(selection.toString() || '').trim()) return false;
    const range = selection.getRangeAt(0);

    if (typeof range.intersectsNode === 'function') {
        try {
            return range.intersectsNode(container);
        } catch (err) {
            // Fall through to compatibility checks below.
        }
    }

    if (container.contains(range.startContainer) || container.contains(range.endContainer)) {
        return true;
    }

    const ancestor = range.commonAncestorContainer;
    const ancestorEl = ancestor.nodeType === Node.ELEMENT_NODE ? ancestor : ancestor.parentElement;
    return !!(ancestorEl && container.contains(ancestorEl));
}

document.addEventListener('click', function(e) {
    if (e.button !== 0 || e.target.closest('a, button')) return;
    const el = e.target.closest('.tw-expandable');
    if (!el?.classList.contains('tw-has-overflow')) return;
    const body = el.querySelector('.tw-expandable-body');
    if (body && hasSelectedTextInside(body)) return;
    el.classList.toggle('tw-is-open');
});
