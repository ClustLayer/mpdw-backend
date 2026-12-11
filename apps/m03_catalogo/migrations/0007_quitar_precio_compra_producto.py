from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("m03_catalogo", "0006_vinilos_colores_demo"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="productos",
            name="precio_compra",
        ),
    ]