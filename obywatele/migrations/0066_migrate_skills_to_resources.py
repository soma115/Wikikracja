import re

from django.db import migrations
from django.db.models import Q

NAME_MAX_LENGTH = 200
SEPARATORS = re.compile(r'[,;\n]+')


def split_items(text):
    """Split free-text skills/learning wishes into single resource items.

    People wrote comma/semicolon/newline separated lists; each entry becomes
    one resource. Empty entries are dropped and duplicates (case-insensitive)
    keep only their first occurrence.
    """
    items = []
    seen = set()
    for part in SEPARATORS.split(text or ''):
        item = ' '.join(part.split())
        if not item:
            continue
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        items.append(item)
    return items


def truncate_name(item):
    """Resource names are capped; long entries keep their full text in the description."""
    if len(item) <= NAME_MAX_LENGTH:
        return item, ''
    cut = item[: NAME_MAX_LENGTH - 1]
    if ' ' in cut:
        cut = cut.rsplit(' ', 1)[0]
    return cut.rstrip() + '…', item


def migrate_profile_texts_to_resources(apps, schema_editor):
    alias = schema_editor.connection.alias
    Uzytkownik = apps.get_model('obywatele', 'Uzytkownik')
    Entity = apps.get_model('resources', 'Entity')

    existing = {}
    for row in Entity.objects.using(alias).filter(entity_type='resource', assigned_member__isnull=False).values('assigned_member_id', 'resource_kind', 'name').iterator(chunk_size=500):
        existing.setdefault((row['assigned_member_id'], row['resource_kind']), set()).add(row['name'].casefold())

    has_skills = Q(skills_knowledge_hobby__isnull=False) & ~Q(skills_knowledge_hobby='')
    has_learning = Q(want_to_learn__isnull=False) & ~Q(want_to_learn='')
    profiles = Uzytkownik.objects.using(alias).filter(has_skills | has_learning).order_by('pk')

    for profile in profiles.iterator(chunk_size=200):
        for field, kind in (('skills_knowledge_hobby', 'give'), ('want_to_learn', 'need')):
            taken = existing.setdefault((profile.pk, kind), set())
            for item in split_items(getattr(profile, field) or ''):
                name, description = truncate_name(item)
                key = name.casefold()
                if key in taken:
                    continue
                taken.add(key)
                Entity.objects.using(alias).create(entity_type='resource', name=name, description=description, author_id=profile.uid_id, assigned_member_id=profile.pk, resource_kind=kind)


class Migration(migrations.Migration):
    dependencies = [('obywatele', '0065_locality_catalog'), ('resources', '0010_entity_locality')]

    operations = [
        migrations.RunPython(migrate_profile_texts_to_resources, migrations.RunPython.noop),
        migrations.RemoveField(model_name='uzytkownik', name='skills_knowledge_hobby'),
        migrations.RemoveField(model_name='uzytkownik', name='want_to_learn'),
        migrations.RemoveField(model_name='uzytkownik', name='why'),
    ]
