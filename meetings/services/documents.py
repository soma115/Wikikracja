import re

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
    return f'{section_html}\n{base_text}' if base_text else section_html


def append_transcription_html(post_text, snippet_html):
    normalized = plain_text_to_tinymce_html(post_text)
    analysis_bounds = _transcription_analysis_section_bounds(normalized)
    if analysis_bounds:
        analysis_start, analysis_end = analysis_bounds
        analysis_section = normalized[analysis_start:analysis_end]
        transcript_text = f'{normalized[:analysis_start]}{normalized[analysis_end:]}'.strip()
        transcript_text = f'{transcript_text}{snippet_html}' if transcript_text else snippet_html
        return f'{analysis_section}\n{transcript_text}'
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


TRANSCRIPTION_TOPIC_CHAPTER_RE = re.compile(r'<h2\b[^>]*data-transcription-topic="1"[^>]*>(.*?)</h2>', re.IGNORECASE | re.DOTALL)
TRANSCRIPTION_TOPIC_CHAPTER_TASK_RE = re.compile(r'data-task-id="(\d+)"')


def transcription_topic_chapter_html(task_id, task_title, when=None):
    """Structural chapter heading marking the start of a discussed-activity section.

    Chapters are server-generated only; the transcript parser treats them as
    structural data rather than participant speech.
    """
    when = when or timezone.now()
    local_when = timezone.localtime(when)
    label = _('Topic')
    return f'<h2 data-transcription-topic="1" data-task-id="{int(task_id)}">[{local_when.strftime("%H:%M")}] {escape(str(label))}: {escape(str(task_title))}</h2>'


def _last_chapter_task_id(text):
    """Task id of the final topic chapter before the analysis section, if any."""
    text = strip_transcription_analysis_section(text or '')
    last = None
    for match in TRANSCRIPTION_TOPIC_CHAPTER_RE.finditer(text):
        task_match = TRANSCRIPTION_TOPIC_CHAPTER_TASK_RE.search(match.group(0))
        if task_match:
            last = int(task_match.group(1))
    return last


def append_transcription_topic_chapter(*, task_id, task_title, when=None, actor=None):
    """Append a topic chapter heading to the daily transcript document.

    Direct repetition of the same topic does not duplicate the heading; returning
    to an earlier topic after another chapter creates a new chronological chapter.
    """
    when = when or timezone.now()
    local_when = timezone.localtime(when)
    day = local_when.date()
    title = _('Meeting transcripts — %(date)s') % {'date': day.strftime('%Y-%m-%d')}
    slug = _daily_post_slug(day)

    system_category = PostCategory.get_system_category()
    post, _created = Post.objects.get_or_create(slug=slug, defaults={'title': title, 'text': '', 'visibility': Post.Visibility.GROUP, 'category': system_category, 'author': None})

    snippet = transcription_topic_chapter_html(task_id, task_title, when)
    with transaction.atomic():
        post = Post.objects.select_for_update().get(pk=post.pk)
        if _last_chapter_task_id(post.text) == int(task_id):
            return post
        post.text = append_transcription_html(post.text, snippet)
        post.updated_by = actor
        post.save(update_fields=['text', 'updated_by', 'updated'])
    return post
