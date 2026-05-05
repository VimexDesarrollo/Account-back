from django.db import models

from .expense_category import CategoryDriveFile


class FileCrossReference(models.Model):
    """Relación de consulta configurada: filas en source_file pueden cotejarse en target_file."""

    source_file = models.ForeignKey(
        CategoryDriveFile,
        on_delete=models.CASCADE,
        related_name='cross_refs',
        verbose_name='Archivo fuente',
    )
    target_file = models.ForeignKey(
        CategoryDriveFile,
        on_delete=models.CASCADE,
        related_name='referenced_by',
        verbose_name='Archivo destino',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Referencia cruzada de archivo'
        verbose_name_plural = 'Referencias cruzadas de archivos'
        unique_together = [('source_file', 'target_file')]

    def __str__(self):
        return f'{self.source_file} → {self.target_file}'
