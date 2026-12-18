import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('bookkeeping', '0050_remove_paymentdue_payment_due_shared_period_unique_and_more'),
        ('obywatele', '0065_locality_catalog'),
    ]

    operations = [
        migrations.RenameField(
            model_name='partner',
            old_name='city',
            new_name='city_legacy',
        ),
        migrations.RenameField(
            model_name='partner',
            old_name='country',
            new_name='country_legacy',
        ),
        migrations.AddField(
            model_name='partner',
            name='locality',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='partners', to='obywatele.locality', verbose_name='City / Commune'),
        ),
        migrations.AddField(
            model_name='partner',
            name='country',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='partners', to='obywatele.country', verbose_name='Country'),
        ),
    ]
