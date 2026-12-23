from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, models, transaction
from django.db.models import Count, OuterRef, Prefetch, Subquery
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


class ChatRoomQuerySet(models.QuerySet):
    """Create linked discussion rooms for objects inserted in bulk."""

    def bulk_create(self, objs, *args, **kwargs):
        from django.db import transaction

        instances = list(objs)
        with transaction.atomic():
            created = super().bulk_create(instances, *args, **kwargs)
            self._bulk_create_discussion_rooms(created)
        return created

    def _bulk_create_discussion_rooms(self, instances):
        from django.contrib.auth import get_user_model

        if not instances:
            return

        source_app = self.model._meta.app_label
        object_ids = [instance.pk for instance in instances if not instance.chat_room_id]
        existing = {room.source_object_id: room for room in Room.objects.filter(source_app=source_app, source_object_id__in=object_ids)}
        users = list(get_user_model().objects.filter(is_active=True).values_list('pk', flat=True))
        rooms_to_create = []

        for instance in instances:
            if instance.chat_room_id:
                room = Room.objects.filter(pk=instance.chat_room_id, source_app=source_app, source_object_id=instance.pk).first()
                if room is None:
                    raise IntegrityError(f'Bulk-created {source_app} #{instance.pk} links to an inconsistent chat room')
                existing[instance.pk] = room
                continue
            room = existing.get(instance.pk)
            if room is None:
                public = instance.chat_room_public
                archived = instance.chat_room_archived
                founder_id = getattr(instance, 'author_id', None) or getattr(instance, 'created_by_id', None)
                room = Room(title=instance.get_chat_room_title(), public=public, archived=archived, protected=True, founder_id=founder_id, source_app=source_app, source_object_id=instance.pk)
                rooms_to_create.append(room)
            existing[instance.pk] = room
            instance.chat_room_id = room.pk

        if rooms_to_create:
            Room.objects.bulk_create(rooms_to_create)
            existing.update({room.source_object_id: room for room in rooms_to_create})

        for instance in instances:
            if not instance.chat_room_id:
                instance.chat_room_id = existing[instance.pk].pk

        links = [instance for instance in instances if instance.chat_room_id]
        if links:
            self.model.objects.bulk_update(links, ['chat_room'])

        memberships = [Room.allowed.through(room_id=room.pk, user_id=user_id) for room in existing.values() for user_id in users]
        if memberships:
            Room.allowed.through.objects.bulk_create(memberships, ignore_conflicts=True)
            Room.apply_default_notification_preferences([room.pk for room in rooms_to_create], users)


class RoomQuerySet(models.QuerySet):
    def direct_messages(self):
        return self.filter(public=False, source_app='', source_object_id__isnull=True, system_key__isnull=True, federated_instance_url__isnull=True)

    def one_to_one(self):
        member_count = Room.allowed.through.objects.filter(room_id=OuterRef('pk')).values('room_id').annotate(count=Count('pk')).values('count')
        return self.direct_messages().annotate(_member_count=Subquery(member_count)).filter(_member_count=2)


class ChatRoomModel(models.Model):
    """Abstract base for models that have an optional associated chat room."""

    chat_room = models.OneToOneField("chat.Room", null=True, blank=True, on_delete=models.PROTECT, related_name="%(class)s", verbose_name=_("Chat room"))
    objects = ChatRoomQuerySet.as_manager()

    class Meta:
        abstract = True

    @property
    def chat_room_public(self):
        return True

    @property
    def chat_room_archived(self):
        return False

    def get_chat_room_url(self):
        if self.chat_room_id:
            return f"{reverse('chat:chat')}#room_id={self.chat_room_id}"
        return None

    @property
    def chat_room_url(self):
        return self.get_chat_room_url()


class Room(models.Model):
    """
    A room for people to chat in.
    """

    # Allowed users
    allowed = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="rooms")

    # For 1to1 chats
    public = models.BooleanField(default=True)

    # For old chats without activity
    archived = models.BooleanField(default=False)

    # Room title
    title = models.CharField(max_length=255, unique=True)

    # List of users who saw all messages in this chat
    seen_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="seen_rooms")

    # List of users who disabled notifications (including default room preferences)
    muted_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='muted_rooms')

    # Users who explicitly disabled notifications for this room.
    manually_muted_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='manually_muted_rooms')

    # Last activity timestamp
    last_activity = models.DateTimeField(auto_now=True)

    # Denormalized snapshot of the last message — lets the sidebar render previews without joining Message.
    last_message_text = models.CharField(max_length=200, blank=True, default='')
    last_message_sender = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='last_message_in_rooms')
    last_message_at = models.DateTimeField(null=True, blank=True)
    last_message_anonymous = models.BooleanField(default=False)

    # Protected rooms (for tasks, voting) should not be auto-deleted by chat_rooms command
    protected = models.BooleanField(default=False)

    # User who created this room (null for rooms created before this field was added)
    founder = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='founded_rooms')

    # Marks the special guest-facing room automatically created for public groups
    is_inbox = models.BooleanField(default=False)

    # Stable identifier for rooms managed by the application itself
    system_key = models.CharField(max_length=50, blank=True, null=True, unique=True)

    # Source app/object for rooms created by other apps (tasks, votes, etc.)
    source_app = models.CharField(max_length=50, blank=True, default='', db_index=True)
    source_object_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)

    # Remote Wikikracja instance for federated chat rooms.
    federated_instance_url = models.URLField(max_length=500, blank=True, null=True, unique=True)
    federated_instance_name = models.CharField(max_length=255, blank=True, default='')
    federation_outbound_secret_ciphertext = models.TextField(blank=True, default='')
    federation_inbound_secret_ciphertext = models.TextField(blank=True, default='')
    federation_peer_configured = models.BooleanField(null=True, blank=True)
    federation_communication_ok = models.BooleanField(null=True, blank=True)
    federation_last_checked_at = models.DateTimeField(null=True, blank=True)
    federation_last_communication_at = models.DateTimeField(null=True, blank=True)

    objects = RoomQuerySet.as_manager()

    @property
    def has_federation_outbound_secret(self):
        return bool(self.federation_outbound_secret_ciphertext)

    @property
    def has_federation_inbound_secret(self):
        return bool(self.federation_inbound_secret_ciphertext)

    SOURCE_URL_NAMES = {'tasks': 'tasks:detail', 'board': 'board:view_post', 'glosowania': 'glosowania:details', 'ankiety': 'ankiety:detail'}
    DEFAULT_MUTED_SOURCE_APPS = frozenset({'tasks', 'board', 'glosowania', 'ankiety'})
    # System rooms whose traffic is noisy by design and should not notify the whole group.
    DEFAULT_MUTED_SYSTEM_KEYS = frozenset({'meeting'})

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('source_app', 'source_object_id'), name='chat_room_source_uniq'),
            models.CheckConstraint(condition=models.Q(source_object_id__isnull=True) | ~models.Q(source_app=''), name='chat_room_source_app_ck'),
        ]

    def has_default_muted_notifications(self):
        """Return whether new members should initially mute this room."""
        return bool(self.federated_instance_url or self.source_app in self.DEFAULT_MUTED_SOURCE_APPS or self.system_key in self.DEFAULT_MUTED_SYSTEM_KEYS)

    @classmethod
    def apply_default_notification_preferences(cls, room_ids, user_ids):
        """Mute newly added users in rooms whose default is notifications-off."""
        if not room_ids or not user_ids:
            return
        muted_room_ids = (
            cls.objects.filter(pk__in=room_ids)
            .filter(models.Q(federated_instance_url__isnull=False) | models.Q(source_app__in=cls.DEFAULT_MUTED_SOURCE_APPS) | models.Q(system_key__in=cls.DEFAULT_MUTED_SYSTEM_KEYS))
            .values_list('pk', flat=True)
        )
        cls.muted_by.through.objects.bulk_create([cls.muted_by.through(room_id=room_id, user_id=user_id) for room_id in muted_room_ids for user_id in user_ids], ignore_conflicts=True)

    @classmethod
    def enable_notifications_after_message(cls, room_id, user_id):
        """Enable room notifications for a user after they send a message."""
        cls.muted_by.through.objects.filter(room_id=room_id, user_id=user_id).delete()
        cls.manually_muted_by.through.objects.filter(room_id=room_id, user_id=user_id).delete()

    @property
    def source_url(self):
        """Return the canonical URL of the content this room discusses."""
        url_name = self.SOURCE_URL_NAMES.get(self.source_app)
        if not url_name or not self.source_object_id:
            return None
        return reverse(url_name, kwargs={'pk': self.source_object_id})

    @staticmethod
    def create_inbox():
        """Ensure the system rooms exist and return the Inbox room."""
        from .services import ensure_system_rooms

        return ensure_system_rooms().get('inbox')

    def __str__(self):
        return self.title

    @property
    def is_direct_message(self):
        return not self.public and not self.source_app and self.source_object_id is None and self.system_key is None and self.federated_instance_url is None

    def get_other(self, user):
        assert self.is_direct_message
        # Use prefetched data if available to avoid extra query
        if hasattr(self, '_prefetched_objects_cache') and 'allowed' in self._prefetched_objects_cache:
            other_users = [allowed_user for allowed_user in self.allowed.all() if allowed_user.id != user.id]
        else:
            other_users = list(self.allowed.exclude(id=user.id)[:2])
        return other_users[0] if len(other_users) == 1 else None

    def clean_title(self):
        """Return title without source prefix for linked rooms."""
        if self.source_app == 'tasks' and self.source_object_id and self.title.startswith(f'Task #{self.source_object_id}: '):
            return self.title[len(f'Task #{self.source_object_id}: ') :]
        if self.source_app == 'glosowania' and self.source_object_id and self.title.startswith(f'{self.source_object_id}. '):
            return self.title[len(f'{self.source_object_id}. ') :]
        if self.source_app == 'board' and self.source_object_id and self.title.startswith(f'Document #{self.source_object_id}: '):
            return self.title[len(f'Document #{self.source_object_id}: ') :]
        if self.source_app == 'ankiety' and self.source_object_id and self.title.startswith(f'Survey #{self.source_object_id}: '):
            return self.title[len(f'Survey #{self.source_object_id}: ') :]
        return self.title

    # Name that user will see in chats list
    def displayed_name(self, user):
        title_len = 90
        if not self.is_direct_message:
            title = self.clean_title()
            return title[:title_len] if len(title) > title_len else title

        get_user = self.get_other(user)
        if get_user is not None:
            name = get_user.get_full_name() or get_user.username
            # Clip long names to match room title length
            return name[:title_len] if len(name) > title_len else name
        else:
            return "--"

    @property  # adds 'getter', 'setter' and 'deleter' methods
    def group_name(self):
        """
        Returns the Channels Group name that sockets should
        subscribe to to get sent messages as they are generated.
        """
        return "room-%s" % self.id

    @staticmethod
    def find_all_with_users(*users):
        """Return direct-message rooms containing the given users."""
        user_ids = {user.pk for user in users}
        if not user_ids or len(user_ids) > 2:
            return Room.objects.none()

        rooms = Room.objects.one_to_one().filter(allowed__id__in=user_ids)
        for user_id in user_ids:
            rooms = rooms.filter(allowed__id=user_id)
        return rooms.distinct()

    @staticmethod
    def find_with_users(*users):
        """
        Returns first matching room.
        """
        return Room.find_all_with_users(*users).first()

    @classmethod
    def get_or_create_for_users(cls, *users):
        """Get or create a private one-to-one room for exactly two users."""
        user_ids = sorted({user.pk for user in users})
        if len(user_ids) != 2:
            raise ValueError('A direct message requires exactly two distinct users.')

        room = cls.find_with_users(*users)
        if room is not None:
            return room

        base_title = '-'.join(sorted(user.username for user in users))
        for attempt in range(10):
            suffix = '' if attempt == 0 else f' [DM {user_ids[0]}-{user_ids[1]}-{attempt}]'
            title = f'{base_title[: 255 - len(suffix)]}{suffix}'
            try:
                with transaction.atomic():
                    room = cls.objects.create(title=title, public=False)
                    room.allowed.set(users)
                return room
            except IntegrityError:
                room = cls.find_with_users(*users)
                if room is not None:
                    return room
        raise IntegrityError(f'Could not create a direct message for users {user_ids[0]} and {user_ids[1]}')

    @classmethod
    def create_all_one2one_rooms(cls):
        """Create or update private 1-to-1 rooms for every pair of active users."""
        User = get_user_model()
        active_users = User.objects.filter(is_active=True)
        for i in active_users:
            for j in active_users:
                if i == j:
                    continue
                cls.get_or_create_for_users(i, j)

    @staticmethod
    def find_private_rooms_for_user_pairs(user, other_user_ids):
        """
        Optimized: Find all private 1-to-1 rooms between the given user and multiple other users.
        Returns a dictionary mapping other_user_id to Room object.
        This uses a constant number of database queries instead of N queries.
        Args:
            user: The main user
            other_user_ids: List or queryset of user IDs to find rooms with
        Returns:
            dict: {other_user_id: Room} for found rooms
        """
        # Materialize once and keep membership checks constant-time.
        other_user_ids = set(other_user_ids)

        if not other_user_ids:
            return {}

        # Find all private rooms where:
        # 1. public=False
        # 2. user is in allowed
        # 3. room has exactly 2 users (1-to-1)
        # 4. at least one of the other_user_ids is also in allowed
        rooms = Room.objects.one_to_one().filter(allowed=user).filter(allowed__id__in=other_user_ids).prefetch_related('allowed').distinct()

        # Build mapping: other_user_id -> room
        result = {}

        # We need to check each room to find which other user from the pair it corresponds to
        # Since these are 1-to-1 rooms, there should be exactly one other user besides the main user
        for room in rooms:
            # Read the other user from prefetched members instead of querying per room.
            other_users = [member for member in room.allowed.all() if member.id != user.id]
            if len(other_users) == 1 and other_users[0].id in other_user_ids:
                result[other_users[0].id] = room

        return result

    @classmethod
    def get_members_excluding(cls, room_id, user_id):
        """
        Get all room members except a specific user.
        Uses a single query with prefetch_related for efficiency.
        Args:
            room_id: The room ID
            user_id: User ID to exclude
        Returns:
            QuerySet[User]: Allowed users except the excluded one
        """
        try:
            room = cls.objects.get(id=room_id)
            return room.allowed.exclude(id=user_id)
        except cls.DoesNotExist:
            return get_user_model().objects.none()

    @classmethod
    def get_membership_preferences_bulk(cls, room_id, user_ids):
        """
        Bulk fetch membership preferences (seen/muted status) for multiple users in a room.
        Returns dict: {user_id: {'seen': bool, 'muted': bool}}
        Uses 2 queries regardless of number of users.
        Args:
            room_id: The room ID
            user_ids: List of user IDs to check
        Returns:
            dict: Mapping user_id to their preferences
        """
        if not user_ids:
            return {}

        # try:
        #     room = cls.objects.get(id=room_id)
        # except (cls.DoesNotExist):
        #     return {user_id: {'seen': False, 'muted': False} for user_id in user_ids}

        users = (
            get_user_model()
            .objects.filter(id__in=user_ids)
            .prefetch_related(
                Prefetch('seen_rooms', queryset=cls.objects.filter(id=room_id), to_attr='prefetched_seen_rooms'),
                Prefetch('muted_rooms', queryset=cls.objects.filter(id=room_id), to_attr='prefetched_muted_rooms'),
            )
        )
        message_rows = list(Message.objects.filter(room_id=room_id).values_list('id', 'sender_id'))
        message_ids = [message_id for message_id, _sender_id in message_rows]
        read_pairs = set(MessageReadBy.objects.filter(message_id__in=message_ids, user_id__in=user_ids).values_list('message_id', 'user_id'))

        result = {}
        for user in users:
            has_unread = any(sender_id != user.id and (message_id, user.id) not in read_pairs for message_id, sender_id in message_rows)
            is_seen = bool(user.prefetched_seen_rooms) or (bool(message_rows) and not has_unread)
            result[user.id] = {'seen': is_seen, 'muted': bool(user.prefetched_muted_rooms)}

        # Fill in missing users (shouldn't happen but defensive)
        for user_id in user_ids:
            if user_id not in result:
                result[user_id] = {'seen': False, 'muted': False}

        return result


class Message(models.Model):
    # 'sender' must be 'null=True' for anonymouse messages in email (search for 'if m.anonymous:').
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    time = models.DateTimeField(auto_now=True)
    text = models.TextField()
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="messages")
    anonymous = models.BooleanField(default=False)

    # Guest contact details for messages submitted by non-logged-in users
    guest_email = models.EmailField(blank=True, default='')
    guest_name = models.CharField(max_length=255, blank=True, default='')
    sender_display_name = models.CharField(max_length=255, blank=True, default='')

    # ZMIANA 2 — cytowanie: opcjonalne odwołanie do wiadomości-rodzica
    reply_to = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='replies')

    # JSONField stores vote lists and chat reaction lists keyed by reaction type.
    reactions = models.JSONField(default=dict, null=True, blank=True)

    # Stable id used to make incoming federated messages idempotent.
    federation_message_id = models.CharField(max_length=64, blank=True, null=True, unique=True)
    federation_source_url = models.URLField(max_length=500, blank=True, default='')
    federation_source_message_id = models.CharField(max_length=100, blank=True, default='')
    federated_read_by = models.JSONField(default=list, blank=True)

    class Meta:
        unique_together = ('sender', 'text', 'room', 'time')
        indexes = [models.Index(fields=['room', 'time'], name='chat_message_room_time_asc_idx')]


# Store changes history separately,
# so you don't have to deal with it unless you need it
class MessageHistory(models.Model):
    """
    All states of given message will be associated with this object.
    They can be easily retrieved like MessageHistory#entries.
    """

    message = models.OneToOneField(Message, on_delete=models.CASCADE)


class MessageHistoryEntry(models.Model):
    """Stores state of message that is no longer relevant"""

    history = models.ForeignKey(MessageHistory, on_delete=models.CASCADE, related_name="entries")
    text = models.TextField()
    time = models.DateTimeField(auto_now=True)


class MessageAttachment(models.Model):
    type = models.CharField(max_length=255)
    filename = models.CharField(max_length=255)
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="attachments")

    class Meta:
        indexes = [models.Index(fields=['message'], name='chat_messageattachment_msg_idx')]


# ZMIANA 4C — "przeczytane przez": śledzenie kto przeczytał daną wiadomość
class MessageReadBy(models.Model):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='read_by')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='read_messages')

    class Meta:
        unique_together = ('message', 'user')
        indexes = [models.Index(fields=['message'], name='chat_msgreadby_message_idx')]
