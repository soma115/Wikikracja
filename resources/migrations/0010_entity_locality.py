import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ('resources', '0009_remove_legacyentityreference'),
        ('obywatele', '0065_locality_catalog'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='entity',
            name='entity_financial_no_location',
        ),
        migrations.RenameField(
            model_name='entity',
            old_name='city',
            new_name='city_legacy',
        ),
        migrations.AddField(
            model_name='entity',
            name='locality',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='resource_entities', to='obywatele.locality', verbose_name='City / Commune'),
        ),
        migrations.AddConstraint(
            model_name='entity',
            constraint=models.CheckConstraint(
                condition=(~Q(entity_type='financial_asset') | (Q(country__isnull=True) & Q(locality__isnull=True) & Q(city_legacy='') & Q(street='') & Q(house_number='') & Q(apartment_number=''))), name='entity_financial_no_location'
            ),
        ),
    ]
