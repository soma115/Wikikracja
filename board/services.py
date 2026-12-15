from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Post, PostCategory

TRANSCRIPT_SLUG_PREFIX = 'transkrypcje-'


def _daily_post_slug(day):
    return f'{TRANSCRIPT_SLUG_PREFIX}{day.isoformat()}'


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

    snippet = f'[{local_when.strftime("%H:%M")}] {speaker_name}: {text.strip()}'
    with transaction.atomic():
        post = Post.objects.select_for_update().get(pk=post.pk)
        separator = '' if not post.text else ('' if post.text.endswith('\n') else '\n')
        post.text = f'{post.text}{separator}{snippet}\n'
        post.updated_by = actor
        post.save(update_fields=['text', 'updated_by', 'updated'])
    return post
