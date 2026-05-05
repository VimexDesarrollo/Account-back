from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0017_add_step_sequence_to_expensecategory'),
    ]

    operations = [
        migrations.CreateModel(
            name='ExchangeRate',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateField(unique=True, verbose_name='Fecha')),
                ('banxico_rate', models.DecimalField(blank=True, decimal_places=4, max_digits=10, null=True, verbose_name='Banxico')),
                ('bank_name', models.CharField(blank=True, default='', max_length=100, verbose_name='Banco comercial')),
                ('bank_sale', models.DecimalField(blank=True, decimal_places=4, max_digits=10, null=True, verbose_name='Venta')),
                ('bank_purchase', models.DecimalField(blank=True, decimal_places=4, max_digits=10, null=True, verbose_name='Compra')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Tipo de cambio',
                'verbose_name_plural': 'Tipos de cambio',
                'ordering': ['-date'],
            },
        ),
    ]
