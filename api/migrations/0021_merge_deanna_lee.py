from django.db import migrations


def merge_deanna_lee(apps, schema_editor):
    Owner = apps.get_model("api", "Owner")
    Property = apps.get_model("api", "Property")

    try:
        canonical = Owner.objects.get(pk=179)   # D Anna Lee
        duplicate = Owner.objects.get(pk=191)   # DeAnnaLee
    except Owner.DoesNotExist:
        return  # no-op in test / fresh databases

    Property.objects.filter(owner=duplicate).update(owner=canonical)
    duplicate.delete()


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0020_update_vimex_owner_contacts"),
    ]

    operations = [
        migrations.RunPython(merge_deanna_lee, noop),
    ]
