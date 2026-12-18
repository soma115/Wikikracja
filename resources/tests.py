from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from resources.models import Entity
from resources.services import match_active_offers_for_needs


class EntityModelTests(TestCase):
    def test_resource_can_be_assigned_to_a_member_or_the_community(self):
        user = get_user_model().objects.create_user(username='entity-member')
        profile = user.uzytkownik

        member_entity = Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Community drill', author=user, assigned_member=profile)
        community_entity = Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.BORROW, name='Shared meeting room', author=user, is_community_owned=True)

        self.assertEqual(member_entity.assigned_member, profile)
        self.assertEqual(member_entity.assignment_scope, Entity.AssignmentScope.MEMBER)
        self.assertEqual(community_entity.assignment_scope, Entity.AssignmentScope.COMMUNITY)
        self.assertIsNone(community_entity.assigned_member)

    def test_resource_address_display_uses_only_dedicated_address_fields(self):
        user = get_user_model().objects.create_user(username='entity-address')
        profile = user.uzytkownik
        entity = Entity(
            entity_type=Entity.Type.RESOURCE,
            resource_kind=Entity.ResourceKind.GIVE,
            name='Addressed item',
            author=user,
            assigned_member=profile,
            country=profile.country,
            city_legacy='Gdansk',
            street='Długa',
            house_number='4',
            apartment_number='2',
        )

        self.assertTrue(entity.has_address)
        self.assertEqual(entity.address_display, 'Długa 4, 2\nGdansk, Poland')

        country_only = Entity(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Country only', author=user, assigned_member=profile, country=profile.country)
        self.assertFalse(country_only.has_address)
        self.assertEqual(country_only.address_display, '')

    def test_entity_cannot_be_assigned_to_a_member_and_community_together(self):
        user = get_user_model().objects.create_user(username='entity-conflicting-assignment')

        with self.assertRaises(IntegrityError), transaction.atomic():
            Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Conflicting assignment', assigned_member=user.uzytkownik, is_community_owned=True)

    def test_inactive_member_cannot_be_assigned_to_a_new_entity(self):
        author = get_user_model().objects.create_user(username='entity-author')
        inactive_user = get_user_model().objects.create_user(username='entity-inactive-member', is_active=False)
        entity = Entity(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Inactive member item', author=author, assigned_member=inactive_user.uzytkownik)

        with self.assertRaises(ValidationError) as error:
            entity.full_clean()

        self.assertIn('assigned_member', error.exception.message_dict)

    def test_deleting_assigned_member_leaves_entity_unassigned(self):
        user = get_user_model().objects.create_user(username='entity-deleted-member')
        entity = Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Former member item', author=user, assigned_member=user.uzytkownik)

        user.delete()
        entity.refresh_from_db()

        self.assertIsNone(entity.assigned_member_id)
        self.assertEqual(entity.assignment_scope, Entity.AssignmentScope.UNASSIGNED)

    def test_financial_asset_requires_its_financial_fields(self):
        entity = Entity(entity_type=Entity.Type.FINANCIAL_ASSET, name='Polish zloty')

        with self.assertRaises(ValidationError) as error:
            entity.full_clean()

        self.assertIn('code', error.exception.message_dict)
        self.assertIn('symbol', error.exception.message_dict)

    def test_only_one_financial_asset_can_be_default(self):
        first = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, name='Polish zloty', code='TSTA', symbol='zł', is_currency=True, is_default=True)
        second = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, name='Euro', code='TSTB', symbol='€', is_currency=True, is_default=True)

        first.refresh_from_db()
        self.assertFalse(first.is_default)
        self.assertEqual(Entity.get_default_financial_asset(), second)

    def test_default_financial_asset_falls_back_to_the_first_created(self):
        Entity.objects.filter(entity_type=Entity.Type.FINANCIAL_ASSET).delete()
        first = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, name='Zulu', code='ZZZ', symbol='Z')
        Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, name='Alpha', code='AAA', symbol='A')

        self.assertEqual(Entity.get_default_financial_asset(), first)

    def test_financial_asset_codes_are_unique(self):
        Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, name='First unit', code='TOK', symbol='T')

        with self.assertRaises(IntegrityError), transaction.atomic():
            Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, name='Second unit', code='TOK', symbol='T2')

    def test_retired_physical_asset_type_is_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Entity.objects.create(entity_type='physical_asset', name='Retired physical type')

    def test_resource_names_are_unique_per_member_and_kind(self):
        first_user = get_user_model().objects.create_user(username='resource-owner-first')
        second_user = get_user_model().objects.create_user(username='resource-owner-second')
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Drill', author=first_user, assigned_member=first_user.uzytkownik)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='drill', author=first_user, assigned_member=first_user.uzytkownik)

        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Drill', author=second_user, assigned_member=second_user.uzytkownik)
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.SALE, name='Drill', author=first_user, assigned_member=first_user.uzytkownik)

    def test_community_resource_names_are_unique_per_kind(self):
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Shared tool', is_community_owned=True)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='shared tool', is_community_owned=True)

    def test_user_entity_requires_author_and_assignment(self):
        entity = Entity(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Community drill')

        with self.assertRaises(ValidationError) as error:
            entity.full_clean()

        self.assertIn('author', error.exception.message_dict)
        self.assertIn('assignment_scope', error.exception.message_dict)

    def test_non_resource_entity_cannot_be_closed(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, name='Closed unit', code='CLOSE', symbol='C', is_closed=True)


class ResourceMatchingServiceTests(TestCase):
    def test_matches_exact_normalized_names_for_visible_active_needs_and_offers(self):
        User = get_user_model()
        need_owner = User.objects.create_user(username='matching-need-owner')
        offer_owner = User.objects.create_user(username='matching-offer-owner')
        inactive_owner = User.objects.create_user(username='matching-inactive-owner', is_active=False)
        unrelated_owner = User.objects.create_user(username='matching-unrelated-owner')

        need = Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.NEED, name=' Rower   miejski ', author=need_owner, assigned_member=need_owner.uzytkownik)
        matching_offer = Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='rower miejski', author=unrelated_owner, assigned_member=offer_owner.uzytkownik)
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.BORROW, name='Rower', description='Rower miejski', author=offer_owner, assigned_member=offer_owner.uzytkownik)
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.SALE, name='rower miejski', author=offer_owner, assigned_member=offer_owner.uzytkownik, is_closed=True)
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='rower miejski', assigned_member=inactive_owner.uzytkownik)
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.NEED, name='rower miejski', author=unrelated_owner, assigned_member=unrelated_owner.uzytkownik)

        matches = match_active_offers_for_needs(need_owner, need_owner.uzytkownik)

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]['need'].pk, need.pk)
        self.assertEqual([offer.pk for offer in matches[0]['offers']], [matching_offer.pk])

    def test_active_community_need_and_offer_match_for_active_member(self):
        user = get_user_model().objects.create_user(username='matching-community-member')
        need = Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.NEED, name='Shared winter coats', is_community_owned=True)
        offer = Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Shared winter coats', is_community_owned=True)

        matches = match_active_offers_for_needs(user, user.uzytkownik)

        self.assertEqual([(item['need'].pk, [entity.pk for entity in item['offers']]) for item in matches], [(need.pk, [offer.pk])])

    def test_inactive_user_gets_no_matching_suggestions(self):
        user = get_user_model().objects.create_user(username='matching-inactive-user', is_active=False)

        self.assertEqual(match_active_offers_for_needs(user, user.uzytkownik), [])
