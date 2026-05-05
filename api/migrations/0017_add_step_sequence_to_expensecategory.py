from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0016_add_freeze_to_categorydrivefile'),
    ]

    operations = [
        migrations.AddField(
            model_name='expensecategory',
            name='step_sequence',
            field=models.JSONField(
                blank=True,
                default=list,
                help_text='Lista de {primaryFileId, fallbackFileId} para pre-llenar el modal de búsqueda encadenada.',
                verbose_name='Secuencia de pasos',
            ),
        ),
    ]
