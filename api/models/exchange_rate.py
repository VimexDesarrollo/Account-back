from django.db import models


class ExchangeRate(models.Model):
    """Tipo de cambio diario USD/MXN: Fix Banxico + tasas de banco comercial."""

    date = models.DateField(unique=True, verbose_name='Fecha')
    banxico_rate = models.DecimalField(
        max_digits=10, decimal_places=4,
        null=True, blank=True,
        verbose_name='Banxico',
    )
    bank_name = models.CharField(max_length=100, blank=True, default='', verbose_name='Banco comercial')
    bank_sale = models.DecimalField(
        max_digits=10, decimal_places=4,
        null=True, blank=True,
        verbose_name='Venta',
    )
    bank_purchase = models.DecimalField(
        max_digits=10, decimal_places=4,
        null=True, blank=True,
        verbose_name='Compra',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tipo de cambio'
        verbose_name_plural = 'Tipos de cambio'
        ordering = ['date']

    def __str__(self):
        return f'{self.date} | Banxico: {self.banxico_rate}'
