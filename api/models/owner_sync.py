from django.conf import settings
from django.db import models


class OwnerSyncConfig(models.Model):
    drive_file_id = models.CharField(max_length=200)
    drive_file_name = models.CharField(max_length=255)
    identifier_column = models.CharField(max_length=5)
    identifier_type = models.CharField(
        max_length=20,
        choices=[
            ('email', 'Email'),
            ('property_code', 'Código de propiedad'),
            ('name', 'Nombre (fuzzy)'),
        ],
    )
    field_mappings = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
    )

    class Meta:
        verbose_name = 'Configuración de sincronización de propietarios'

    def __str__(self):
        return f'OwnerSyncConfig [{self.drive_file_name}]'
