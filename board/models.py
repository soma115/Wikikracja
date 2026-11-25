from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files import File
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from categories.models import AbstractCategory
from chat.models import ChatRoomModel

User = get_user_model()


class PostCategory(AbstractCategory):
    SYSTEM_NAME = 'System'

    priority = models.PositiveIntegerField(default=10, verbose_name=_("Priority"))

    @classmethod
    def get_system_category(cls):
        return cls.objects.filter(name=cls.SYSTEM_NAME, is_protected=True).order_by('pk').first()

    def delete(self, *args, **kwargs):
        if self.is_protected:
            raise ValidationError(_("Protected categories cannot be deleted."))
        return super().delete(*args, **kwargs)

    class Meta(AbstractCategory.Meta):
        ordering = ['priority', 'name']
        verbose_name = _("Post Category")
        verbose_name_plural = _("Post Categories")


class Post(ChatRoomModel, models.Model):
    SYSTEM_TITLES = {'start': {'en': 'Start page', 'pl': 'Strona startowa'}, 'footer': {'en': 'Page footer', 'pl': 'Stopka strony'}, 'welcome_email': {'en': 'Welcome email', 'pl': 'Email powitalny'}}
    ARCHIVE_RETENTION_DAYS = 180

    class Visibility(models.TextChoices):
        GROUP = 'group', _('Group')
        PUBLIC = 'public', _('Public')
        ARCHIVE = 'archive', _('Archive')

    title = models.CharField(max_length=200, verbose_name=_("Title"))
    subtitle = models.CharField(max_length=200, null=True, blank=True, verbose_name=_("Subtitle"))
    text = models.TextField(verbose_name=_("Text"))
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name=_("Author"))
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="updated_board_posts", verbose_name=_("Updated by"))
    created = models.DateTimeField(auto_now_add=True, verbose_name=_("Created"))
    updated = models.DateTimeField(auto_now=True, verbose_name=_("Updated"))
    category = models.ForeignKey(PostCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name="posts", verbose_name=_("Category"))
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.GROUP, verbose_name=_("Visibility"))
    is_important = models.BooleanField(default=False, verbose_name=_("Important"))
    featured_image = models.ImageField(upload_to='board/featured/', null=True, blank=True, verbose_name=_("Featured Image"))
    system_key = models.CharField(max_length=50, unique=True, null=True, blank=True, verbose_name=_("System Key"))
    slug = models.SlugField(max_length=200, unique=True, null=True, blank=True, verbose_name=_("Link Alias"))

    def get_display_title(self):
        if self.system_key in self.SYSTEM_TITLES:
            titles = self.SYSTEM_TITLES[self.system_key]
            return titles.get((get_language() or 'en').split('-')[0], titles['en'])
        return self.title

    def __str__(self):
        return self.get_display_title()

    def get_chat_room_title(self):
        return f"Document #{self.id}: {self.get_display_title()}"[:90]

    @property
    def chat_room_public(self):
        return self.visibility == self.Visibility.PUBLIC

    @property
    def chat_room_archived(self):
        return self.visibility == self.Visibility.ARCHIVE

    def save(self, *args, **kwargs):
        with transaction.atomic():
            self._save_with_chat(*args, **kwargs)

    def _save_with_chat(self, *args, **kwargs):
        original = type(self).objects.select_for_update().select_related('category').filter(pk=self.pk).first() if self.pk else None
        self._previous_visibility = original.visibility if original else None
        self._previous_is_important = original.is_important if original else None
        if original and original.system_key:
            self.system_key = original.system_key
            self.visibility = original.visibility
            self.is_important = True
        if self.system_key:
            if self.system_key in self.SYSTEM_TITLES:
                self.title = self.SYSTEM_TITLES[self.system_key]['en']
            system_category = PostCategory.get_system_category()
            if system_category is None:
                system_category = PostCategory.objects.create(name=PostCategory.SYSTEM_NAME, priority=900, is_protected=True)
            self.category_id = system_category.pk
            self.visibility = self.Visibility.PUBLIC
            self.is_important = True
            update_fields = kwargs.get('update_fields')
            if update_fields is not None:
                update_fields = set(update_fields)
                update_fields.update(('category', 'title'))
                kwargs['update_fields'] = tuple(update_fields)
        if original and self._has_document_changes(original, kwargs.get('update_fields')):
            PostVersion.capture(original, self.updated_by)
        return super().save(*args, **kwargs)

    def _has_document_changes(self, original, update_fields=None):
        fields = {
            'title': self.title != original.title,
            'subtitle': self.subtitle != original.subtitle,
            'text': self.text != original.text,
            'category': self.category_id != original.category_id,
            'visibility': self.visibility != original.visibility,
            'is_important': self.is_important != original.is_important,
            'featured_image': self._featured_image_changed(original),
            'slug': self.slug != original.slug,
        }
        if update_fields is not None:
            fields = {name: changed for name, changed in fields.items() if name in update_fields or (name == 'category' and 'category_id' in update_fields)}
        return any(fields.values())

    def _featured_image_changed(self, original):
        if getattr(self.featured_image, '_committed', True) is False:
            return True
        return getattr(self.featured_image, 'name', None) != getattr(original.featured_image, 'name', None)

    def delete(self, *args, **kwargs):
        if self.system_key:
            raise ValidationError(_("System posts cannot be deleted."))
        return super().delete(*args, **kwargs)

    @classmethod
    def get_system_post(cls, system_key):
        return cls.objects.filter(system_key=system_key).first()

    @classmethod
    def visibility_filter_for_user(cls, user, *, include_archive=False):
        if not user.is_authenticated:
            return Q(visibility=cls.Visibility.PUBLIC)
        visible = Q(visibility__in=(cls.Visibility.GROUP, cls.Visibility.PUBLIC)) | Q(system_key__isnull=False)
        if include_archive:
            visible |= Q(visibility=cls.Visibility.ARCHIVE)
        return visible

    @classmethod
    def editable_filter_for_user(cls, user):
        return Q(visibility__in=(cls.Visibility.GROUP, cls.Visibility.PUBLIC))

    def can_edit(self, user):
        return user.is_authenticated and self.visibility != self.Visibility.ARCHIVE


class PostAttachment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='attachments', verbose_name=_("Post"))
    file = models.FileField(upload_to='board/attachments/', verbose_name=_("File"))
    filename = models.CharField(max_length=255, verbose_name=_("Filename"))
    uploaded_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Uploaded At"))

    class Meta:
        verbose_name = _("Post Attachment")
        verbose_name_plural = _("Post Attachments")
        ordering = ['-uploaded_at']


class PostVersion(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='versions', verbose_name=_("Post"))
    version_date = models.DateField(default=timezone.localdate, verbose_name=_("Version date"))
    created_at = models.DateTimeField(default=timezone.now, verbose_name=_("Created"))
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="board_post_versions", verbose_name=_("Updated by"))
    title = models.CharField(max_length=200, verbose_name=_("Title"))
    subtitle = models.CharField(max_length=200, null=True, blank=True, verbose_name=_("Subtitle"))
    text = models.TextField(verbose_name=_("Text"))
    category_name = models.CharField(max_length=255, blank=True, verbose_name=_("Category"))
    visibility = models.CharField(max_length=10, choices=Post.Visibility.choices, default=Post.Visibility.GROUP, verbose_name=_("Visibility"))
    is_important = models.BooleanField(default=False, verbose_name=_("Important"))
    featured_image = models.FileField(upload_to='board/versions/featured/', blank=True, verbose_name=_("Featured Image"))
    featured_image_name = models.CharField(max_length=255, blank=True, verbose_name=_("Featured Image"))
    slug = models.SlugField(max_length=200, null=True, blank=True, verbose_name=_("Link Alias"))

    class Meta:
        ordering = ['-created_at', '-pk']
        constraints = [models.UniqueConstraint(fields=('post', 'version_date'), name='board_post_version_daily_uniq')]

    @classmethod
    def capture(cls, post, actor=None):
        with transaction.atomic():
            current = Post.objects.select_for_update().select_related('category').get(pk=post.pk)
            version, created = cls.objects.get_or_create(
                post=current,
                version_date=timezone.localdate(),
                defaults={
                    'updated_by': actor,
                    'title': current.title,
                    'subtitle': current.subtitle,
                    'text': current.text,
                    'category_name': current.category.name if current.category_id else '',
                    'visibility': current.visibility,
                    'is_important': current.is_important,
                    'featured_image_name': current.featured_image.name if current.featured_image else '',
                    'slug': current.slug,
                },
            )
            if not created:
                return version

            if current.featured_image:
                with current.featured_image.open('rb') as source:
                    version.featured_image.save(current.featured_image.name.rsplit('/', 1)[-1], File(source), save=False)
                version.save(update_fields=('featured_image',))

            for attachment in current.attachments.all():
                version_attachment = PostVersionAttachment.objects.create(version=version, filename=attachment.filename, uploaded_at=attachment.uploaded_at)
                with attachment.file.open('rb') as source:
                    version_attachment.file.save(attachment.file.name.rsplit('/', 1)[-1], File(source), save=True)
            return version


class PostVersionAttachment(models.Model):
    version = models.ForeignKey(PostVersion, on_delete=models.CASCADE, related_name='attachments', verbose_name=_("Version"))
    file = models.FileField(upload_to='board/versions/attachments/', verbose_name=_("File"))
    filename = models.CharField(max_length=255, verbose_name=_("Filename"))
    uploaded_at = models.DateTimeField(verbose_name=_("Uploaded At"))

    class Meta:
        ordering = ['uploaded_at', 'pk']

    def __str__(self):
        return self.filename
