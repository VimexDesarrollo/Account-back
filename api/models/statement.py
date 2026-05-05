from django.db import models

from .property import Property


class ActiveManager(models.Manager):
    """Devuelve solo registros activos (no en papelera)."""
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class TrashManager(models.Manager):
    """Devuelve solo registros en papelera."""
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=False)


class AccountStatement(models.Model):
    """Contenedor de uno o más bloques contables para una propiedad."""

    DRAFT = 'draft'
    PUBLISHED = 'published'
    STATUS_CHOICES = [
        (DRAFT, 'Borrador'),
        (PUBLISHED, 'Publicado'),
    ]

    objects = ActiveManager()
    trash = TrashManager()
    all_objects = models.Manager()

    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name='statements',
        verbose_name='Propiedad',
    )
    period_start = models.DateField(
        null=True,
        blank=True,
        verbose_name='Inicio del periodo',
        help_text='Opcional. Rango general del documento si aplica.',
    )
    period_end = models.DateField(
        null=True,
        blank=True,
        verbose_name='Fin del periodo',
        help_text='Opcional. Rango general del documento si aplica.',
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=DRAFT,
        verbose_name='Estado',
    )
    usd_exchange_rate = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        null=True,
        blank=True,
        verbose_name='Tipo de cambio USD/MXN',
        help_text='Pesos mexicanos por 1 dólar estadounidense.',
    )
    notes = models.TextField(blank=True, default='', verbose_name='Notas internas')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(
        null=True, blank=True, db_index=True,
        verbose_name='Enviado a papelera el',
    )

    class Meta:
        verbose_name = 'Estado de cuenta'
        verbose_name_plural = 'Estados de cuenta'
        ordering = ['-period_start', 'property']
        unique_together = [('property', 'period_start', 'period_end')]

    def __str__(self):
        if self.period_start:
            return f'{self.property.name} — {self.period_start:%b %Y}'
        return f'{self.property.name} — Estado de cuenta'


class StatementSection(models.Model):
    """Un bloque contable (Gastos o Rentas) dentro de un AccountStatement."""

    EXPENSES = 'expenses'
    RENTS = 'rents'
    SECTION_CHOICES = [
        (EXPENSES, 'Gastos'),
        (RENTS, 'Rentas'),
    ]

    MXN = 'MXN'
    USD = 'USD'
    CURRENCY_CHOICES = [
        (MXN, 'Pesos (MXN)'),
        (USD, 'Dólares (USD)'),
    ]

    statement = models.ForeignKey(
        AccountStatement,
        on_delete=models.CASCADE,
        related_name='sections',
        verbose_name='Estado de cuenta',
    )
    section_type = models.CharField(
        max_length=20,
        choices=SECTION_CHOICES,
        verbose_name='Sección',
    )
    currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default=MXN,
        verbose_name='Moneda',
    )
    period_start = models.DateField(null=True, blank=True, verbose_name='Inicio del periodo')
    period_end = models.DateField(null=True, blank=True, verbose_name='Fin del periodo')
    opening_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
        verbose_name='Saldo inicial',
    )
    sort_order = models.PositiveSmallIntegerField(
        default=0,
        verbose_name='Orden',
        help_text='Controla el orden de presentación de las secciones (menor primero)',
    )

    class Meta:
        verbose_name = 'Sección de estado de cuenta'
        verbose_name_plural = 'Secciones de estado de cuenta'
        ordering = ['sort_order', 'section_type']
        unique_together = [('statement', 'section_type', 'currency')]

    def __str__(self):
        period = ''
        if self.period_start and self.period_end:
            period = f' {self.period_start:%d/%m/%Y}-{self.period_end:%d/%m/%Y}'
        return f'{self.get_section_type_display()} ({self.currency}){period}'

    @property
    def closing_balance(self):
        from django.db.models import Sum
        agg = self.lines.aggregate(
            total_income=Sum('income'),
            total_expense=Sum('expense'),
        )
        income = agg['total_income'] or 0
        expense = agg['total_expense'] or 0
        return self.opening_balance + income - expense


class StatementLine(models.Model):
    """Una fila de transacción dentro de una StatementSection."""

    section = models.ForeignKey(
        StatementSection,
        on_delete=models.CASCADE,
        related_name='lines',
        verbose_name='Sección',
    )
    date = models.DateField(null=True, blank=True, verbose_name='Fecha')
    payee = models.CharField(max_length=255, blank=True, default='', verbose_name='Beneficiario / Concepto')
    category = models.CharField(max_length=100, blank=True, default='', verbose_name='Categoría')
    memo = models.TextField(blank=True, default='', verbose_name='Notas / Memo')
    income = models.DecimalField(max_digits=14, decimal_places=2, default=0, verbose_name='Ingreso')
    expense = models.DecimalField(max_digits=14, decimal_places=2, default=0, verbose_name='Gasto')
    sort_order = models.PositiveSmallIntegerField(default=0, verbose_name='Orden')

    class Meta:
        verbose_name = 'Línea de estado de cuenta'
        verbose_name_plural = 'Líneas de estado de cuenta'
        ordering = ['sort_order', 'date']

    def __str__(self):
        return f'{self.date} | {self.payee} | {self.income} / {self.expense}'
