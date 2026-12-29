# Standard library imports
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

# Third party imports
from captcha.models import CaptchaStore
from django.conf import settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.translation import gettext as _
from PIL import Image
from push_notifications.models import GCMDevice

# Local folder imports
from chat.models import Message, MessageReadBy, Room
from chat.tests.utils import make_user
from tests.factories import PostFactory


class ChatViewsTest(TestCase):
    def setUp(self):
        # self.client is provided by default in Django TestCase
        self.user = make_user("chatuser")
        self.room = Room.objects.create(title="PublicRoom", public=True)
        self.room.allowed.add(self.user)

    def test_chat_view_requires_login(self):
        response = self.client.get(reverse("chat:chat"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])

    def test_chat_view_authenticated(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("chat:chat"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-dictation-label=')
        self.assertIn('Open related content', response.context['translations'])
        self.assertTrue(response.context['translations']['Open related content'])

    def test_newly_accepted_citizen_gets_existing_public_rooms(self):
        from unittest.mock import patch

        from core.signals import citizen_accepted

        new_user = make_user("newcitizen")
        other_user = make_user('existing-dm-member')
        group_document = PostFactory(title='Group document', visibility='group').chat_room
        archived_document = PostFactory(title='Archived document', visibility='archive').chat_room
        group_document.allowed.remove(new_user)
        archived_document.allowed.remove(new_user)
        dm = Room.objects.create(title='chatuser-existing-dm-member', public=False)
        dm.allowed.set([self.user, other_user])
        self.room.allowed.remove(new_user)
        with patch("chat.signals.Room.create_all_one2one_rooms"):
            citizen_accepted.send(sender=self.__class__, user=new_user)

        self.assertTrue(self.room.allowed.filter(pk=new_user.pk).exists())
        self.assertTrue(group_document.allowed.filter(pk=new_user.pk).exists())
        self.assertTrue(archived_document.allowed.filter(pk=new_user.pk).exists())
        self.assertFalse(dm.allowed.filter(pk=new_user.pk).exists())

    def test_room_list_shows_exact_unread_message_count(self):
        other = make_user("chatother")
        read_message = Message.objects.create(room=self.room, sender=other, text="Read")
        Message.objects.create(room=self.room, sender=other, text="Unread")
        MessageReadBy.objects.create(message=read_message, user=self.user)
        second_room = Room.objects.create(title="SecondPublicRoom", public=True)
        second_room.allowed.add(self.user)
        Message.objects.create(room=second_room, sender=other, text="Unread 2")
        Message.objects.create(room=second_room, sender=other, text="Unread 3")
        self.client.force_login(self.user)

        response = self.client.get(reverse("chat:chat"))

        room = next(room for room in response.context["public_rooms_active"] if room.pk == self.room.pk)
        self.assertEqual(room.unread_message_count, 1)
        self.assertEqual(response.context["chat_section_unread_counts"]["public"], 3)
        self.assertContains(response, '<span class="tw-chat-count">1</span>')
        self.assertContains(response, '<span class="tw-chat-count tw-chat-count--section">3</span>')

    def test_room_list_keeps_deleted_sender_initials_for_last_message(self):
        former_member = make_user('former-room-member')
        former_member.first_name = 'Jan'
        former_member.last_name = 'Kowalski'
        former_member.save(update_fields=['first_name', 'last_name'])
        Message.objects.create(room=self.room, sender=former_member, text='Last message')

        from chat.signals import cleanup_user_chat_rooms

        cleanup_user_chat_rooms(sender=type(former_member), user=former_member)
        former_member.delete()
        self.client.force_login(self.user)

        response = self.client.get(reverse('chat:chat'))

        self.assertContains(response, 'tw-room-link-sender">JK:')

    def test_room_list_does_not_count_own_messages_as_unread(self):
        Message.objects.create(room=self.room, sender=self.user, text="My message")
        self.client.force_login(self.user)

        response = self.client.get(reverse("chat:chat"))

        room = next(room for room in response.context["public_rooms_active"] if room.pk == self.room.pk)
        self.assertEqual(room.unread_message_count, 0)

    def test_chat_view_includes_document_rooms(self):
        from board.models import Post

        post = Post.objects.create(title="Board doc", text="<p>content</p>", author=self.user)
        self.assertIsNotNone(post.chat_room)

        self.client.force_login(self.user)
        response = self.client.get(reverse("chat:chat"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(post.chat_room, response.context["posts_tree_active"])

    def test_chat_view_includes_survey_rooms(self):
        survey_room = Room.objects.create(title="Survey #1: Feedback", source_app="ankiety", source_object_id=1, protected=True)
        survey_room.allowed.add(self.user)

        self.client.force_login(self.user)
        response = self.client.get(reverse("chat:chat"))

        self.assertEqual(response.status_code, 200)
        self.assertIn(survey_room, response.context["surveys_tree_active"])
        self.assertContains(response, 'data-category="surveys"')
        self.assertContains(response, 'data-room-kind="survey"')

    def test_document_room_is_not_listed_as_private(self):
        from board.models import Post

        post = Post.objects.create(title="Group document", text="<p>content</p>", author=self.user)
        document_room = post.chat_room

        self.client.force_login(self.user)
        response = self.client.get(reverse("chat:chat"))

        self.assertIn(document_room, response.context["posts_tree_active"])
        self.assertNotIn(document_room, response.context["private_active"])

    def test_search_rooms_requires_login(self):
        response = self.client.get(reverse("chat:search_rooms"), {"q": "Public"})
        self.assertEqual(response.status_code, 302)

    def test_search_rooms_includes_archived_public_rooms_but_not_private_rooms(self):
        archived = Room.objects.create(title="PublicRoom Archive", public=True, archived=True)
        archived.allowed.add(self.user)
        private = Room.objects.create(title="PublicRoom private", public=False, archived=True)
        private.allowed.add(self.user)
        self.client.force_login(self.user)

        response = self.client.get(reverse("chat:search_rooms"), {"q": "publicroom"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["rooms"], [{"id": self.room.id, "title": "PublicRoom", "archived": False}, {"id": archived.id, "title": "PublicRoom Archive", "archived": True}])

    def test_mention_suggestion_requires_room_membership(self):
        candidate = make_user("candidate")
        candidate.first_name = "Anna"
        candidate.save(update_fields=["first_name"])
        self.room.allowed.add(candidate)
        url = reverse("chat:mention_suggestion", args=[self.room.pk])

        self.assertEqual(self.client.get(url, {"q": "Ann"}).status_code, 302)
        outsider = make_user("outsider")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(url, {"q": "Ann"}).status_code, 404)

    def test_mention_suggestion_matches_name_but_inserts_username(self):
        candidate = make_user("candidate")
        candidate.first_name = "Anna"
        candidate.last_name = "Nowak"
        candidate.save(update_fields=["first_name", "last_name"])
        self.room.allowed.add(candidate)
        self.client.force_login(self.user)
        url = reverse("chat:mention_suggestion", args=[self.room.pk])

        self.assertEqual(self.client.get(url, {"q": "ann"}).json(), {"user": {"username": "candidate", "name": "Anna Nowak"}})
        self.assertEqual(self.client.get(url, {"q": "now"}).json()["user"]["username"], "candidate")
        self.assertEqual(self.client.get(url, {"q": "candi"}).json()["user"]["username"], "candidate")
        self.assertEqual(self.client.get(url, {"q": "CANDI"}).json()["user"]["username"], "candidate")

    def test_mention_suggestion_only_uses_members_of_selected_private_room(self):
        candidate = make_user("privatecandidate")
        private = Room.objects.create(title="Private mention", public=False)
        private.allowed.add(self.user, candidate)
        self.client.force_login(self.user)

        self.assertEqual(self.client.get(reverse("chat:mention_suggestion", args=[private.pk]), {"q": "private"}).json()["user"]["username"], "privatecandidate")
        self.assertIsNone(self.client.get(reverse("chat:mention_suggestion", args=[self.room.pk]), {"q": "private"}).json()["user"])

    def test_mention_suggestion_never_guesses_among_multiple_matches(self):
        for username in ("anna1", "anna2"):
            candidate = make_user(username)
            self.room.allowed.add(candidate)
        self.client.force_login(self.user)
        url = reverse("chat:mention_suggestion", args=[self.room.pk])

        self.assertIsNone(self.client.get(url, {"q": "anna"}).json()["user"])
        self.assertEqual(self.client.get(url, {"q": "anna1"}).json()["user"]["username"], "anna1")

    def test_mention_suggestion_ignores_nonmembers_inactive_users_and_self(self):
        make_user("other")
        inactive = make_user("inactive")
        inactive.is_active = False
        inactive.save(update_fields=["is_active"])
        self.room.allowed.add(inactive)
        self.client.force_login(self.user)
        url = reverse("chat:mention_suggestion", args=[self.room.pk])

        self.assertIsNone(self.client.get(url, {"q": "other"}).json()["user"])
        self.assertIsNone(self.client.get(url, {"q": "inactive"}).json()["user"])
        self.assertIsNone(self.client.get(url, {"q": "chatuser"}).json()["user"])
        self.assertIsNone(self.client.get(url, {"q": ""}).json()["user"])

    def test_add_room_get_requires_login(self):
        response = self.client.get(reverse("chat:add_room"))
        self.assertEqual(response.status_code, 302)

    def test_add_room_get_authenticated(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("chat:add_room"))
        self.assertEqual(response.status_code, 200)

    def test_add_room_post_creates_room_and_redirects(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("chat:add_room"), {"title": "NowyPokój"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Room.objects.filter(title="NowyPokój").exists())

    def test_add_room_ajax_returns_created_room_id(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("chat:add_room"), {"title": "Pokój z popupu"}, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["room_id"], Room.objects.get(title="Pokój z popupu").id)

    def test_add_room_post_duplicate_title_shows_form_errors(self):
        self.client.force_login(self.user)
        self.client.post(reverse("chat:add_room"), {"title": "Powtórzony"})
        response = self.client.post(reverse("chat:add_room"), {"title": "powtórzony"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Room.objects.filter(title="powtórzony").exists())

    def test_add_room_post_empty_title_shows_form_errors(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("chat:add_room"), {"title": ""})
        self.assertEqual(response.status_code, 200)

    def test_upload_image_requires_login(self):
        # upload_image wymaga zalogowania — anonim jest przekierowany do logowania
        response = self.client.post("/chat/upload/")
        self.assertEqual(response.status_code, 302)
        self.assertIn(settings.LOGIN_URL, response["Location"])

    def test_upload_image_authenticated_returns_json(self):
        self.client.force_login(self.user)
        response = self.client.post("/chat/upload/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("filenames", response.json())

    def test_upload_image_preserves_rgb_png_color_transparency(self):
        source_image = Image.new("RGB", (2, 2), (255, 0, 0))
        source_image.putpixel((1, 1), (0, 255, 0))
        source = io.BytesIO()
        source_image.save(source, format="PNG", transparency=(255, 0, 0))
        upload = SimpleUploadedFile("transparent.png", source.getvalue(), content_type="image/png")
        self.client.force_login(self.user)

        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            response = self.client.post("/chat/upload/", {"images": upload})

            self.assertEqual(response.status_code, 200)
            filename = response.json()["filenames"][0]
            with Image.open(Path(media_root) / "uploads" / filename) as stored:
                self.assertEqual(stored.format, "WEBP")
                self.assertEqual(stored.mode, "RGBA")
                self.assertEqual(stored.getchannel("A").getextrema(), (0, 255))

    def test_open_dm_title_collision_does_not_modify_an_unrelated_room(self):
        self.client.force_login(self.user)
        other = make_user('title-collision-other')
        unrelated = Room.objects.create(title='chatuser-title-collision-other', public=True)

        response = self.client.get(reverse('chat:open_dm', kwargs={'pk': other.pk}))

        unrelated.refresh_from_db()
        dm = Room.find_with_users(self.user, other)
        self.assertEqual(response.status_code, 302)
        self.assertIsNotNone(dm)
        self.assertNotEqual(dm.pk, unrelated.pk)
        self.assertTrue(unrelated.public)
        self.assertFalse(unrelated.allowed.filter(pk__in=[self.user.pk, other.pk]).exists())

    def test_open_dm_creates_room_when_missing(self):
        self.client.force_login(self.user)
        other = make_user("other")
        self.assertIsNone(Room.find_with_users(self.user, other))

        response = self.client.get(reverse("chat:open_dm", kwargs={"pk": other.pk}))

        room = Room.find_with_users(self.user, other)
        self.assertIsNotNone(room)
        self.assertFalse(room.public)
        self.assertEqual(set(room.allowed.all()), {self.user, other})
        self.assertEqual(response.status_code, 302)
        self.assertIn(f"#room_id={room.id}", response["Location"])

    def test_open_dm_uses_existing_room(self):
        self.client.force_login(self.user)
        other = make_user("other")
        existing = Room.objects.create(title="chatuser-other", public=False)
        existing.allowed.set([self.user, other])

        response = self.client.get(reverse("chat:open_dm", kwargs={"pk": other.pk}))

        self.assertEqual(Room.objects.filter(public=False, allowed=self.user).filter(allowed=other).count(), 1)
        self.assertIn(f"#room_id={existing.id}", response["Location"])

    def test_open_dm_reactivates_archived_room(self):
        self.client.force_login(self.user)
        other = make_user("other")
        archived = Room.objects.create(title="chatuser-other", public=False, archived=True)
        archived.allowed.set([self.user, other])

        response = self.client.get(reverse("chat:open_dm", kwargs={"pk": other.pk}))

        archived.refresh_from_db()
        self.assertFalse(archived.archived)
        self.assertIn(f"#room_id={archived.id}", response["Location"])

    def test_open_dm_self_redirects_to_chat_root(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("chat:open_dm", kwargs={"pk": self.user.pk}))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("#room_id=", response["Location"])


class RenameRoomViewTest(TestCase):
    def setUp(self):
        self.user = make_user("renamer")
        self.public_room = Room.objects.create(title="StaraNazwa", public=True, protected=False)
        self.public_room.allowed.add(self.user)
        self.protected_room = Room.objects.create(title="Chroniony", public=True, protected=True)
        self.protected_room.allowed.add(self.user)
        self.private_room = Room.objects.create(title="renamer-other", public=False)
        self.private_room.allowed.add(self.user)

    def _rename(self, room, title):
        return self.client.post(reverse("chat:rename_room", kwargs={"room_id": room.id}), data=json.dumps({"title": title}), content_type="application/json")

    def test_rename_requires_login(self):
        response = self._rename(self.public_room, "Nowa")
        self.assertEqual(response.status_code, 302)

    def test_rename_public_room_succeeds(self):
        self.client.force_login(self.user)
        response = self._rename(self.public_room, "NowaNazwa")
        self.assertEqual(response.status_code, 200)
        self.public_room.refresh_from_db()
        self.assertEqual(self.public_room.title, "NowaNazwa")

    def test_rename_protected_room_denied(self):
        self.client.force_login(self.user)
        response = self._rename(self.protected_room, "Zmieniony")
        self.assertEqual(response.status_code, 404)
        self.protected_room.refresh_from_db()
        self.assertEqual(self.protected_room.title, "Chroniony")

    def test_rename_private_room_denied(self):
        self.client.force_login(self.user)
        response = self._rename(self.private_room, "Zmieniony")
        self.assertEqual(response.status_code, 404)

    def test_rename_to_duplicate_title_returns_400(self):
        Room.objects.create(title="JuzIstnieje", public=True)
        self.client.force_login(self.user)
        response = self._rename(self.public_room, "JuzIstnieje")
        self.assertEqual(response.status_code, 400)

    def test_rename_to_same_name_succeeds(self):
        self.client.force_login(self.user)
        response = self._rename(self.public_room, "StaraNazwa")
        self.assertEqual(response.status_code, 200)

    def test_rename_empty_title_returns_400(self):
        self.client.force_login(self.user)
        response = self._rename(self.public_room, "")
        self.assertEqual(response.status_code, 400)

    def test_rename_non_member_denied(self):
        outsider = make_user("outsider2")
        self.client.force_login(outsider)
        response = self._rename(self.public_room, "Próba")
        self.assertEqual(response.status_code, 403)

    def test_rename_get_method_not_allowed(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("chat:rename_room", kwargs={"room_id": self.public_room.id}))
        self.assertEqual(response.status_code, 405)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class GuestMessageViewTest(TestCase):
    def setUp(self):
        cache.clear()
        Room.objects.filter(system_key='inbox').delete()
        self.inbox = Room.objects.create(title="Inbox", public=True, protected=True, is_inbox=True, system_key='inbox')

    def _captcha_data(self):
        store = CaptchaStore.objects.create(challenge='test', response='test')
        return {'guest_email': 'guest@example.com', 'guest_name': 'Jan Kowalski', 'message': 'Hello from a guest', 'captcha_0': store.hashkey, 'captcha_1': 'test'}

    def test_guest_message_get(self):
        response = self.client.get(reverse("contact"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, _("Send a message"))

    def test_guest_message_post_creates_message(self):
        response = self.client.post(reverse("contact"), self._captcha_data())
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context.get('sent'))
        self.assertTrue(Message.objects.filter(room=self.inbox, anonymous=True).exists())
        message = Message.objects.get(room=self.inbox, anonymous=True)
        self.assertEqual(message.guest_email, 'guest@example.com')
        self.assertEqual(message.guest_name, 'Jan Kowalski')
        self.assertIn('Jan Kowalski', message.text)
        self.assertIn('guest@example.com', message.text)
        self.assertIn('Hello from a guest', message.text)

    def test_guest_message_post_invalid_captcha(self):
        data = self._captcha_data()
        data['captcha_1'] = 'wrong'
        response = self.client.post(reverse("contact"), data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Message.objects.filter(room=self.inbox).exists())

    def test_guest_message_rate_limit(self):
        for i in range(3):
            data = self._captcha_data()
            data['message'] = f'Message {i}'
            self.client.post(reverse("contact"), data)
        self.assertEqual(Message.objects.filter(room=self.inbox).count(), 3)

        # Fourth message should be rejected by the rate limiter
        data = self._captcha_data()
        data['message'] = 'Message 4'
        response = self.client.post(reverse("contact"), data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Message.objects.filter(room=self.inbox).count(), 3)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class PushDeviceRegisterViewTest(TestCase):
    """Regression tests for FCM device registration allowing multiple active devices per user."""

    def setUp(self):
        cache.clear()
        self.user = make_user("pushuser")
        self.other = make_user("otherpush")

    def _register(self, token, device_type=None, display_mode=None, user=None):
        self.client.force_login(user or self.user)
        payload = {'platform': 'fcm', 'registration_id': token}
        if device_type:
            payload['device_type'] = device_type
        if display_mode:
            payload['display_mode'] = display_mode
        return self.client.post(reverse("chat:push_register"), data=json.dumps(payload), content_type="application/json")

    def test_register_creates_active_fcm_device(self):
        response = self._register('token1')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        device = GCMDevice.objects.get(user=self.user, registration_id='token1')
        self.assertTrue(device.active)
        self.assertEqual(device.cloud_message_type, 'FCM')

    def test_register_second_device_keeps_first_active(self):
        """Multiple devices for the same user can be active simultaneously."""
        self._register('token1')
        self._register('token2')
        active = GCMDevice.objects.filter(user=self.user, active=True)
        self.assertEqual(active.count(), 2)
        self.assertEqual(sorted(active.values_list('registration_id', flat=True)), ['token1', 'token2'])

    def test_register_same_token_twice_does_not_duplicate(self):
        self._register('token1')
        self._register('token1')
        self.assertEqual(GCMDevice.objects.filter(user=self.user, registration_id='token1').count(), 1)

    def test_register_reassigns_token_from_other_user(self):
        self._register('other_desktop', device_type='desktop', user=self.other)
        self._register('my_mobile', device_type='mobile')
        self._register('shared_token', user=self.other)
        response = self._register('shared_token')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json().get('debounced', False))
        self.assertFalse(GCMDevice.objects.filter(user=self.other, registration_id='shared_token').exists())
        device = GCMDevice.objects.get(registration_id='shared_token')
        self.assertEqual(device.user, self.user)
        self.assertTrue(device.active)
        self.assertTrue(GCMDevice.objects.get(user=self.other, registration_id='other_desktop').active)
        self.assertTrue(GCMDevice.objects.get(user=self.user, registration_id='my_mobile').active)

    def test_register_saves_device_type(self):
        response = self._register('token1', device_type='mobile')
        self.assertEqual(response.status_code, 200)
        device = GCMDevice.objects.get(user=self.user, registration_id='token1')
        self.assertEqual(device.name, 'mobile')

    def test_register_saves_display_mode(self):
        response = self._register('token1', device_type='mobile', display_mode='standalone')
        self.assertEqual(response.status_code, 200)
        device = GCMDevice.objects.get(user=self.user, registration_id='token1')
        self.assertEqual(device.application_id, 'standalone')

    def _unregister(self, token):
        self.client.force_login(self.user)
        return self.client.post(reverse("chat:push_unregister"), data=json.dumps({'platform': 'fcm', 'registration_id': token}), content_type="application/json")

    def test_unregister_deactivates_device(self):
        self._register('token1')
        response = self._unregister('token1')
        self.assertEqual(response.status_code, 200)
        device = GCMDevice.objects.get(user=self.user, registration_id='token1')
        self.assertFalse(device.active)

    def test_unregister_cannot_deactivate_another_users_token(self):
        self._register('other_token', user=self.other)
        response = self._unregister('other_token')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['deactivated'], 0)
        self.assertTrue(GCMDevice.objects.get(user=self.other, registration_id='other_token').active)

    def test_reregister_reactivates_same_row_and_preserves_mobile_and_desktop(self):
        mobile_response = self._register('mobile_token', device_type='mobile', display_mode='standalone')
        mobile_id = mobile_response.json()['device_id']
        desktop_id = self._register('desktop_token', device_type='desktop', display_mode='browser').json()['device_id']
        self.assertEqual(self._unregister('mobile_token').json()['deactivated'], 1)
        cache.set('push_reg_debounce:mobile_token', True)

        for cached in (True, False):
            with self.subTest(cached=cached):
                if not cached:
                    cache.delete('push_reg_debounce:mobile_token')
                response = self._register('mobile_token', device_type='mobile', display_mode='standalone')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['device_id'], mobile_id)
                self.assertFalse(response.json()['created'])
                self.assertEqual(GCMDevice.objects.filter(user=self.user).count(), 2)
                self.assertEqual(
                    set(GCMDevice.objects.filter(user=self.user, active=True).values_list('pk', 'name', 'application_id')), {(mobile_id, 'mobile', 'standalone'), (desktop_id, 'desktop', 'browser')}
                )


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class PushNotificationAckViewTest(TestCase):
    def setUp(self):
        self.user = make_user('ackuser')
        self.client.force_login(self.user)

    def _ack(self, payload):
        return self.client.post(reverse('chat:push_ack'), data=json.dumps(payload), content_type='application/json')

    def test_ack_parses_status_and_delivery_metadata(self):
        for status in ('shown', 'skipped', 'error', 'clicked'):
            with self.subTest(status=status), patch('chat.push_api.log') as log:
                payload = {'notification_id': 'test-notification', 'tag': 'chat-123', 'status': status, 'source': 'fcm-background', 'reason': 'test reason', 'user_agent': 'test agent'}
                response = self._ack(payload)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {'success': True})
                logger, unused = (log.warning, log.debug) if status == 'error' else (log.debug, log.warning)
                logger.assert_called_once()
                unused.assert_not_called()
                line = logger.call_args.args[0]
                for field in (f'user={self.user.id}', 'notification_id=test-notification', f'status={status}', 'source=fcm-background', 'tag=chat-123', "reason='test reason'", "ua='test agent'"):
                    self.assertIn(field, line)

    def test_shown_ack_updates_presence_but_other_statuses_do_not(self):
        with patch('chat.push_api.publish_presence') as publish:
            self._ack({'status': 'shown', 'source': 'fcm-background'})
            self.user.uzytkownik.refresh_from_db()
            self.assertEqual(self.user.uzytkownik.last_presence_source, 'push')
            publish.assert_called_once()

            timestamp = self.user.uzytkownik.last_presence_at
            self._ack({'status': 'skipped', 'source': 'fcm-background'})
            self.user.uzytkownik.refresh_from_db()
            self.assertEqual(self.user.uzytkownik.last_presence_at, timestamp)

    def test_ack_only_updates_authenticated_sender_presence(self):
        other = make_user('other-ack-user')
        self._ack({'status': 'shown', 'source': 'fcm-background'})
        self.assertIsNotNone(self.user.uzytkownik.last_presence_at)
        self.assertIsNone(other.uzytkownik.last_presence_at)

    def test_ack_accepts_missing_metadata_for_legacy_clients(self):
        with patch('chat.push_api.log') as log:
            response = self._ack({})
        self.assertEqual(response.status_code, 200)
        log.debug.assert_called_once()
        for field in ('notification_id=?', 'status=unknown', 'source=unknown'):
            self.assertIn(field, log.debug.call_args.args[0])

    def test_ack_rejects_non_object_json(self):
        self.client.raise_request_exception = False
        for payload in (None, [], 'not-an-object', 7):
            with self.subTest(payload=payload):
                self.assertEqual(self._ack(payload).status_code, 400)

    def test_ack_rejects_malformed_json(self):
        for body in ('{', b'\xff'):
            with self.subTest(body=body), patch('chat.push_api.log') as log:
                response = self.client.post(reverse('chat:push_ack'), data=body, content_type='application/json')
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {'error': 'Invalid JSON'})
                log.debug.assert_not_called()
                log.warning.assert_not_called()
