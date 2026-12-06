from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("m05_clientes", "0003_tipos_cliente_color"),
    ]

    operations = [
        migrations.CreateModel(
            name="ClienteAutorizacionMarketing",
            fields=[
                ("id_autorizacion", models.BigAutoField(db_column="id_autorizacion", primary_key=True, serialize=False)),
                ("finalidad", models.CharField(db_column="finalidad", default="MARKETING_OFERTAS", max_length=40)),
                (
                    "version_texto",
                    models.CharField(
                        db_column="version_texto",
                        default="PENDIENTE_APROBACION_JURIDICA",
                        max_length=80,
                    ),
                ),
                ("canal", models.CharField(db_column="canal", default="whatsapp", max_length=30)),
                ("activa", models.BooleanField(db_column="activa", default=True)),
                ("fecha_otorgamiento", models.DateTimeField(auto_now_add=True, db_column="fecha_otorgamiento")),
                ("fecha_revocacion", models.DateTimeField(blank=True, db_column="fecha_revocacion", null=True)),
                (
                    "id_cliente",
                    models.ForeignKey(
                        db_column="id_cliente",
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="autorizaciones_marketing",
                        to="m05_clientes.clientes",
                    ),
                ),
            ],
            options={
                "db_table": "Cliente_autorizacion_marketing",
                "indexes": [
                    models.Index(
                        fields=["id_cliente", "finalidad", "activa"],
                        name="idx_cli_mkt_act",
                    )
                ],
            },
        ),
    ]