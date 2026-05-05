from django.db import models


class ExpenseCategory(models.Model):
    """Categoría de gasto predefinida. Puede estar ligada a uno o más archivos de Drive."""

    name = models.CharField(max_length=100, verbose_name='Nombre')
    slug = models.SlugField(unique=True, verbose_name='Slug')
    sort_order = models.PositiveSmallIntegerField(default=0, verbose_name='Orden')
    step_sequence = models.JSONField(
        default=list,
        blank=True,
        verbose_name='Secuencia de pasos',
        help_text='Lista de {primaryFileId, fallbackFileId} para pre-llenar el modal de búsqueda encadenada.',
    )

    class Meta:
        verbose_name = 'Categoría de gasto'
        verbose_name_plural = 'Categorías de gasto'
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name


class CategoryDriveFile(models.Model):
    """Un archivo de Drive (Excel/Sheet) vinculado a una categoría de gasto."""

    category = models.ForeignKey(
        ExpenseCategory,
        on_delete=models.CASCADE,
        related_name='drive_files',
        verbose_name='Categoría',
    )
    drive_file_id = models.CharField(max_length=200, verbose_name='ID de archivo en Drive')
    drive_file_name = models.CharField(max_length=255, blank=True, default='', verbose_name='Nombre del archivo')
    column_mapping = models.JSONField(
        default=dict, blank=True,
        verbose_name='Mapeo de columnas',
        help_text='Ej: {"A": "date", "B": "payee", "F": "expense"}',
    )
    frozen_columns = models.PositiveSmallIntegerField(
        default=0,
        verbose_name='Columnas congeladas',
        help_text='Número de columnas a fijar desde la izquierda (0 = ninguna)',
    )
    frozen_rows = models.PositiveSmallIntegerField(
        default=0,
        verbose_name='Filas congeladas',
        help_text='Número de filas de datos a fijar desde arriba (0 = ninguna)',
    )

    class Meta:
        verbose_name = 'Archivo Drive de categoría'
        verbose_name_plural = 'Archivos Drive de categoría'
        unique_together = [('category', 'drive_file_id')]

    def __str__(self):
        return f'{self.category.name} — {self.drive_file_name or self.drive_file_id}'
