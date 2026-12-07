from django.db import migrations

PRINCIPALES = ("SUPER", "ATLAS", "EVERY", "MACAR")


def crear_proveedores(apps, schema_editor):
    Proveedores = apps.get_model("m14_proveedores", "Proveedores")
    for nombre in PRINCIPALES:
        Proveedores.objects.get_or_create(
            nombre=nombre,
            defaults={"tipo_documento": "NIT", "numero_documento": "", "estado": True},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("m14_proveedores", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(crear_proveedores, migrations.RunPython.noop),
    ]