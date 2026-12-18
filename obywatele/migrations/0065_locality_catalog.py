import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('obywatele', '0064_uzytkownik_dashboard_hidden_tiles'),
    ]

    operations = [
        migrations.CreateModel(
            name='Locality',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('geonameid', models.PositiveIntegerField(unique=True, verbose_name='GeoNames ID')),
                ('name', models.CharField(max_length=200, verbose_name='Locality name')),
                ('search_key', models.CharField(max_length=200, verbose_name='Normalized search key')),
                ('feature_code', models.CharField(max_length=10, verbose_name='Feature code')),
                ('population', models.PositiveIntegerField(default=0, verbose_name='Population')),
                ('admin1_code', models.CharField(blank=True, default='', max_length=20, verbose_name='Admin1 code')),
                ('admin2_code', models.CharField(blank=True, default='', max_length=20, verbose_name='Admin2 code')),
                ('admin1_name', models.CharField(blank=True, default='', max_length=200, verbose_name='Admin1 name')),
                ('admin2_name', models.CharField(blank=True, default='', max_length=200, verbose_name='Admin2 name')),
                ('is_active', models.BooleanField(default=True, verbose_name='Active')),
                ('country', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='localities', to='obywatele.country', verbose_name='Country')),
            ],
            options={
                'verbose_name': 'Locality',
                'verbose_name_plural': 'Localities',
                'ordering': ('name', 'pk'),
                'indexes': [models.Index(fields=['country', 'search_key'], name='locality_country_key_idx')],
            },
        ),
        migrations.CreateModel(
            name='LocalityName',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('key', models.CharField(max_length=200, verbose_name='Normalized name key')),
                ('locality', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='alt_names', to='obywatele.locality', verbose_name='Locality')),
            ],
            options={
                'verbose_name': 'Locality alternate name',
                'verbose_name_plural': 'Locality alternate names',
                'indexes': [models.Index(fields=['key'], name='locality_name_key_idx')],
                'constraints': [models.UniqueConstraint(fields=('locality', 'key'), name='locality_name_key_unique')],
            },
        ),
        migrations.RenameField(
            model_name='uzytkownik',
            old_name='city',
            new_name='city_legacy',
        ),
        migrations.AddField(
            model_name='uzytkownik',
            name='locality',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='citizens', to='obywatele.locality', verbose_name='City / Commune'),
        ),
    ]
