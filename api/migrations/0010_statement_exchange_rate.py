from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('api', '0009_section_periods_and_optional_statement_periods'),
    ]

    operations = [
        migrations.AddField(
            model_name='accountstatement',
            name='usd_exchange_rate',
            field=models.DecimalField(
                blank=True,
                decimal_places=4,
                help_text='Pesos mexicanos por 1 dólar estadounidense.',
                max_digits=10,
                null=True,
                verbose_name='Tipo de cambio USD/MXN',
            ),
        ),
    ]
