from django.db import models

from .owner import Owner


class Property(models.Model):
    VIMEX = 'vimex'
    STELLA = 'stella'
    COMPANY_CHOICES = [
        (VIMEX, 'Vimex'),
        (STELLA, 'Stella'),
    ]

    property_id = models.CharField(
        max_length=20,
        blank=True,
        default='',
        verbose_name='ID de propiedad',
        help_text='Ej: PROP-001',
    )
    name = models.CharField(max_length=255, verbose_name='Nombre')
    nom_code = models.CharField(
        max_length=50,
        blank=True,
        default='',
        verbose_name='NOM code',
        help_text='Ej: ICONO507',
    )
    reservation_code = models.CharField(
        max_length=100,
        blank=True,
        default='',
        verbose_name='Código de reserva',
        help_text='Ej: A00644-PDC-ICONO507',
    )
    company = models.CharField(
        max_length=20,
        choices=COMPANY_CHOICES,
        default=VIMEX,
        verbose_name='Empresa',
    )
    owner = models.ForeignKey(
        Owner,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='properties',
        verbose_name='Propietario',
    )
    is_active = models.BooleanField(default=True, verbose_name='Activa')
    city = models.CharField(max_length=100, blank=True, default='', verbose_name='Ciudad')
    address = models.TextField(blank=True, default='', verbose_name='Dirección')
    maps_link = models.URLField(max_length=500, blank=True, default='', verbose_name='Link de Maps')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Propiedad'
        verbose_name_plural = 'Propiedades'
        ordering = ['company', 'name']

    def __str__(self):
        return f'[{self.get_company_display()}] {self.name}'
