from django.db import transaction
from django.utils import timezone
from django.utils.html import escape
from django.utils.translation import gettext as _

from board.models import Post, PostCategory
from core.richtext import plain_text_to_tinymce_html

TRANSCRIPT_SLUG_PREFIX = 'transkrypcje-'
TRANSCRIPTION_ANALYSIS_SECTION_MARKER = 'data-transcription-analysis="1"'
TRANSCRIPTION_ANALYSIS_SECTION_END = '</section>'


def _transcription_analysis_section_bounds(text):
    text = text or ''
    lowered = text.lower()
    marker_index = lowered.find(TRANSCRIPTION_ANALYSIS_SECTION_MARKER)
    if marker_index < 0:
        return None
    start = lowered.rfind('<section', 0, marker_index)
    if start < 0:
        return None
    end = lowered.find(TRANSCRIPTION_ANALYSIS_SECTION_END, marker_index)
    if end < 0:
        return None
    return (start, end + len(TRANSCRIPTION_ANALYSIS_SECTION_END))


def has_transcription_analysis_section(text):
    return _transcription_analysis_section_bounds(text) is not None


def strip_transcription_analysis_section(text):
    text = text or ''
    bounds = _transcription_analysis_section_bounds(text)
    if bounds is None:
        return text
    start, end = bounds
    return text[:start] + text[end:]


def replace_transcription_analysis_section(post_text, section_html):
    base_text = plain_text_to_tinymce_html(strip_transcription_analysis_section(post_text)).rstrip()
    return f'{base_text}\n{section_html}' if base_text else section_html


def append_transcription_html(post_text, snippet_html):
    normalized = plain_text_to_tinymce_html(post_text)
    analysis_bounds = _transcription_analysis_section_bounds(normalized)
    if analysis_bounds:
        analysis_start = analysis_bounds[0]
        before_analysis = normalized[:analysis_start].rstrip()
        return f'{before_analysis}{snippet_html}{normalized[analysis_start:]}'
    return f'{normalized}{snippet_html}' if normalized else snippet_html


def _daily_post_slug(day):
    return f'{TRANSCRIPT_SLUG_PREFIX}{day.isoformat()}'


def _escape_multiline_html(text):
    normalized = text.strip().replace('\r\n', '\n').replace('\r', '\n')
    return escape(normalized).replace('\n', '<br>')


def transcription_entry_html(time_label=None, speaker_name=None, text=''):
    prefix = ''
    if time_label and speaker_name:
        prefix = f'[{escape(str(time_label))}] {escape(str(speaker_name))}: '
    return f'<p>{prefix}{_escape_multiline_html(text)}</p>'


def append_transcription_entry(*, speaker_name, text, when=None, actor=None):
    """Append one transcribed segment to the meeting-transcript document of the day.

    The document is a regular GROUP post (slug ``transkrypcje-YYYY-MM-DD``), so it
    shows up on the board's group tab. Appends are serialized with ``select_for_update``
    to survive concurrent uploads from multiple participants.
    """
    when = when or timezone.now()
    local_when = timezone.localtime(when)
    day = local_when.date()
    title = _('Meeting transcripts — %(date)s') % {'date': day.strftime('%Y-%m-%d')}
    slug = _daily_post_slug(day)

    system_category = PostCategory.get_system_category()
    post, _created = Post.objects.get_or_create(slug=slug, defaults={'title': title, 'text': '', 'visibility': Post.Visibility.GROUP, 'category': system_category, 'author': None})

    snippet = transcription_entry_html(local_when.strftime('%H:%M'), speaker_name, text)
    with transaction.atomic():
        post = Post.objects.select_for_update().get(pk=post.pk)
        post.text = append_transcription_html(post.text, snippet)
        post.updated_by = actor
        post.save(update_fields=['text', 'updated_by', 'updated'])
    return post
