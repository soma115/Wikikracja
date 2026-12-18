import importlib

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import SimpleTestCase, TransactionTestCase

from obywatele.models import Country
from resources.models import Entity

skills_migration = importlib.import_module('obywatele.migrations.0066_migrate_skills_to_resources')


class SplitItemsTest(SimpleTestCase):
    def test_splits_on_commas_semicolons_and_newlines(self):
        self.assertEqual(skills_migration.split_items('Python, cooking; Go\nspanish'), ['Python', 'cooking', 'Go', 'spanish'])

    def test_drops_empty_entries_and_collapses_whitespace(self):
        self.assertEqual(skills_migration.split_items('  , ,\n  a  b  ;'), ['a b'])

    def test_deduplicates_case_insensitively_keeping_first_occurrence(self):
        self.assertEqual(skills_migration.split_items('Python, python, PYTHON'), ['Python'])

    def test_empty_input_gives_no_items(self):
        self.assertEqual(skills_migration.split_items(''), [])
        self.assertEqual(skills_migration.split_items(None), [])


class TruncateNameTest(SimpleTestCase):
    def test_short_item_is_used_verbatim_without_description(self):
        name, description = skills_migration.truncate_name('Python')
        self.assertEqual(name, 'Python')
        self.assertEqual(description, '')

    def test_long_item_is_truncated_at_word_boundary_with_full_text_in_description(self):
        item = 'word ' * 60 + 'tail'
        name, description = skills_migration.truncate_name(item)
        self.assertLessEqual(len(name), 200)
        self.assertTrue(name.endswith('…'))
        self.assertFalse(name[:-1].endswith(' '))
        self.assertEqual(description, item)


class DropRetiredElibraryBookMigrationTest(TransactionTestCase):
    migration = ('obywatele', '0058_drop_retired_elibrary_book')

    def setUp(self):
        super().setUp()
        self.assertTrue(connection.vendor == 'sqlite' and connection.creation.is_in_memory_db(connection.settings_dict['NAME']), 'Migration tests require an in-memory test database')
        self.addCleanup(self.drop_legacy_table)
        MigrationRecorder(connection).record_unapplied(*self.migration)
        self.addCleanup(self.restore_migrations)

    def drop_legacy_table(self):
        with connection.cursor() as cursor:
            cursor.execute('DROP TABLE IF EXISTS "elibrary_book"')

    def restore_migrations(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_drops_legacy_book_table_and_preserves_uploader_account(self):
        Country.objects.get_or_create(code='PL', defaults={'name': 'Poland'})
        user = get_user_model().objects.create_user(username='legacy-elibrary-uploader')
        user_table = connection.ops.quote_name(get_user_model()._meta.db_table)
        with connection.cursor() as cursor:
            cursor.execute(f'CREATE TABLE "elibrary_book" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "uploader_id" bigint NULL REFERENCES {user_table} ("id") DEFERRABLE INITIALLY DEFERRED)')
            cursor.execute('INSERT INTO "elibrary_book" ("uploader_id") VALUES (%s)', [user.pk])

        MigrationExecutor(connection).migrate([self.migration])

        self.assertNotIn('elibrary_book', connection.introspection.table_names())
        self.assertTrue(get_user_model().objects.filter(pk=user.pk).exists())

    def test_succeeds_when_legacy_book_table_is_absent(self):
        self.assertNotIn('elibrary_book', connection.introspection.table_names())

        MigrationExecutor(connection).migrate([self.migration])

        self.assertNotIn('elibrary_book', connection.introspection.table_names())


class MigrateSkillsToResourcesMigrationTest(TransactionTestCase):
    migration = ('obywatele', '0066_migrate_skills_to_resources')

    def setUp(self):
        super().setUp()
        self.assertTrue(connection.vendor == 'sqlite' and connection.creation.is_in_memory_db(connection.settings_dict['NAME']), 'Migration tests require an in-memory test database')
        MigrationRecorder(connection).record_unapplied(*self.migration)
        self.addCleanup(self.restore_migrations)
        table = connection.ops.quote_name('obywatele_uzytkownik')
        with connection.cursor() as cursor:
            cursor.execute(f'ALTER TABLE {table} ADD COLUMN "skills_knowledge_hobby" varchar(1866) NULL')
            cursor.execute(f'ALTER TABLE {table} ADD COLUMN "want_to_learn" varchar(622) NULL')
            cursor.execute(f'ALTER TABLE {table} ADD COLUMN "why" varchar(662) NULL')

    def restore_migrations(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def set_profile_texts(self, profile, *, skills='', learn=''):
        table = connection.ops.quote_name('obywatele_uzytkownik')
        with connection.cursor() as cursor:
            cursor.execute(f'UPDATE {table} SET "skills_knowledge_hobby" = %s, "want_to_learn" = %s WHERE "id" = %s', [skills, learn, profile.pk])

    def profile_columns(self):
        with connection.cursor() as cursor:
            return {column.name for column in connection.introspection.get_table_description(cursor, 'obywatele_uzytkownik')}

    def test_skills_become_give_resources_and_learning_wishes_become_needs(self):
        Country.objects.get_or_create(code='PL', defaults={'name': 'Poland'})
        user = get_user_model().objects.create_user(username='skills-migration-user', is_active=True)
        profile = user.uzytkownik
        self.set_profile_texts(profile, skills='Mediation, writing, mediation', learn='Go; Spanish\nGo')

        MigrationExecutor(connection).migrate([self.migration])

        offers = Entity.objects.filter(assigned_member=profile, resource_kind=Entity.ResourceKind.GIVE)
        needs = Entity.objects.filter(assigned_member=profile, resource_kind=Entity.ResourceKind.NEED)
        self.assertEqual(sorted(offers.values_list('name', flat=True)), ['Mediation', 'writing'])
        self.assertEqual(sorted(needs.values_list('name', flat=True)), ['Go', 'Spanish'])
        for entity in (*offers, *needs):
            self.assertEqual(entity.author_id, user.pk)
            self.assertEqual(entity.entity_type, Entity.Type.RESOURCE)
            self.assertFalse(entity.is_closed)
        for dropped in ('skills_knowledge_hobby', 'want_to_learn', 'why'):
            self.assertNotIn(dropped, self.profile_columns())

    def test_long_entries_keep_full_text_in_description(self):
        Country.objects.get_or_create(code='PL', defaults={'name': 'Poland'})
        user = get_user_model().objects.create_user(username='skills-migration-long', is_active=True)
        item = 'word ' * 60 + 'tail'
        self.set_profile_texts(user.uzytkownik, skills=item)

        MigrationExecutor(connection).migrate([self.migration])

        entity = Entity.objects.get(assigned_member=user.uzytkownik, resource_kind=Entity.ResourceKind.GIVE)
        self.assertLessEqual(len(entity.name), 200)
        self.assertEqual(entity.description, item)

    def test_existing_member_resource_is_not_duplicated(self):
        Country.objects.get_or_create(code='PL', defaults={'name': 'Poland'})
        user = get_user_model().objects.create_user(username='skills-migration-dupe', is_active=True)
        profile = user.uzytkownik
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, name='python', author=user, assigned_member=profile, resource_kind=Entity.ResourceKind.GIVE)
        self.set_profile_texts(profile, skills='Python, Django')

        MigrationExecutor(connection).migrate([self.migration])

        names = sorted(Entity.objects.filter(assigned_member=profile, resource_kind=Entity.ResourceKind.GIVE).values_list('name', flat=True))
        self.assertEqual(names, ['Django', 'python'])
