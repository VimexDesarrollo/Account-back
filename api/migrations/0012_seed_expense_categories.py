from django.db import migrations


CATEGORIES = [
    (1, 'property_management', 'Property Management'),
    (2, 'almacen', 'Almacén'),
    (3, 'housekeeping', 'Housekeeping'),
    (4, 'lavanderia', 'Lavandería'),
    (5, 'tickets', 'Tickets'),
    (6, 'limpieza', 'Limpieza'),
    (7, 'compras', 'Compras'),
    (8, 'pago_proveedores', 'Pago a proveedores'),
    (9, 'mantenimiento', 'Mantenimiento'),
]


def seed_categories(apps, schema_editor):
    ExpenseCategory = apps.get_model('api', 'ExpenseCategory')
    for sort_order, slug, name in CATEGORIES:
        ExpenseCategory.objects.get_or_create(slug=slug, defaults={'name': name, 'sort_order': sort_order})


def unseed_categories(apps, schema_editor):
    ExpenseCategory = apps.get_model('api', 'ExpenseCategory')
    ExpenseCategory.objects.filter(slug__in=[slug for _, slug, _ in CATEGORIES]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0011_add_expense_category_models'),
    ]

    operations = [
        migrations.RunPython(seed_categories, reverse_code=unseed_categories),
    ]
