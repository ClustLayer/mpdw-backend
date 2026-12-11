# Épica 15: caché de reportes y cuota de procesamiento.

from django.db import migrations, models


def crear_esquema_analitica_rpt(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("CREATE SCHEMA IF NOT EXISTS analitica_rpt;")


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("m01_identidad", "0014_epic21_promociones_demo"),
    ]

    operations = [
        migrations.RunPython(crear_esquema_analitica_rpt, migrations.RunPython.noop),
        migrations.CreateModel(
            name="RptCuotaProcesar",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fecha_bogota", models.DateField(unique=True)),
                ("usos", models.PositiveSmallIntegerField(default=0)),
            ],
            options={"db_table": "rpt_cuota_procesar"},
        ),
        migrations.CreateModel(
            name="RptResultado",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("clave", models.CharField(db_index=True, max_length=64, unique=True)),
                ("filtros_json", models.JSONField()),
                ("payload_json", models.JSONField()),
                ("generado_en", models.DateTimeField(auto_now_add=True)),
                ("fuente", models.CharField(default="oltp", max_length=8)),
                ("fecha_datos_hasta", models.DateField()),
                ("contract_version", models.CharField(max_length=32)),
            ],
            options={
                "db_table": "rpt_resultado",
                "indexes": [models.Index(fields=["generado_en"], name="rpt_resultado_gen_idx")],
            },
        ),
    ]