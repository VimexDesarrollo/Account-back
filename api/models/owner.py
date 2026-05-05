from django.db import models

class Owner(models.Model):
    SPANISH = 'es'
    ENGLISH = 'en'
    LANGUAGE_CHOICES = [
        (SPANISH, 'Español'),
        (ENGLISH, 'Inglés'),
    ]

    owner_id = models.CharField(
        max_length=20,
        unique=True,
        blank=True,
        default='',
        verbose_name='Owner ID',
        help_text='Ej: OWNER-001',
    )
    name = models.CharField(max_length=255, verbose_name='Nombre')
    email = models.TextField(blank=True, default='', verbose_name='Correo electrónico')
    language = models.CharField(
        max_length=2,
        choices=LANGUAGE_CHOICES,
        blank=True,
        default='',
        verbose_name='Idioma',
    )
    nacionalidad = models.CharField(max_length=100, blank=True, default='', verbose_name='Nacionalidad')
    rfc = models.CharField(max_length=20, blank=True, default='', verbose_name='RFC')
    telefono = models.CharField(max_length=30, blank=True, default='', verbose_name='Teléfono')
    notes = models.TextField(blank=True, default='', verbose_name='Notas')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Propietario'
        verbose_name_plural = 'Propietarios'
        ordering = ['name']

    def __str__(self):
        return self.name
