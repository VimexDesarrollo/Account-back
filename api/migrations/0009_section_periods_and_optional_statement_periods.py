from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('api', '0008_add_account_statement_models'),
    ]

    operations = [
        migrations.AlterField(
            model_name='accountstatement',
            name='period_end',
            field=models.DateField(blank=True, help_text='Opcional. Rango general del documento si aplica.', null=True, verbose_name='Fin del periodo'),
        ),
        migrations.AlterField(
            model_name='accountstatement',
            name='period_start',
            field=models.DateField(blank=True, help_text='Opcional. Rango general del documento si aplica.', null=True, verbose_name='Inicio del periodo'),
        ),
        migrations.AddField(
            model_name='statementsection',
            name='period_end',
            field=models.DateField(blank=True, null=True, verbose_name='Fin del periodo'),
        ),
        migrations.AddField(
            model_name='statementsection',
            name='period_start',
            field=models.DateField(blank=True, null=True, verbose_name='Inicio del periodo'),
        ),
    ]
