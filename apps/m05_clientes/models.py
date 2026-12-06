# ==============================================================================
# Modelos del Módulo M05: Clientes - MPDW
# SAD Ref: M05, §8.1. Tablas propias: Clientes, Tipos_cliente.
# ==============================================================================
from django.core.validators import RegexValidator
from django.db import models

color_cliente_validator = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="El color debe ser un código hexadecimal (#RRGGBB).",
)


class Tipos_cliente(models.Model):
    id_tipo_cliente = models.BigAutoField(primary_key=True, db_column="id_tipo_cliente")
    nombre = models.CharField(max_length=50, unique=True, db_column="nombre")
    color = models.CharField(
        max_length=7,
        default="#64748B",
        db_column="color",
        validators=[color_cliente_validator],
    )
    descripcion = models.TextField(blank=True, default="", db_column="descripcion")
    estado = models.BooleanField(default=True, db_column="estado")
    es_tipo_predeterminado = models.BooleanField(default=False, db_column="es_tipo_predeterminado")
    version_fila = models.PositiveIntegerField(default=1, db_column="version_fila")

    class Meta:
        db_table = "Tipos_cliente"


class Clientes(models.Model):
    id_cliente = models.BigAutoField(primary_key=True, db_column="id_cliente")
    nombre = models.CharField(max_length=255, db_column="nombre")
    apellido = models.CharField(max_length=255, blank=True, default="", db_column="apellido")
    numero_telefono = models.CharField(max_length=20, db_column="numero_telefono")
    tiene_whatsapp = models.BooleanField(default=False, db_column="tiene_whatsapp")
    direccion = models.CharField(max_length=255, blank=True, default="", db_column="direccion")
    ciudad = models.CharField(max_length=100, blank=True, default="", db_column="ciudad")
    documento = models.CharField(max_length=30, blank=True, default="", db_column="documento")
    correo = models.EmailField(max_length=255, blank=True, default="", db_column="correo")
    observaciones = models.TextField(blank=True, default="", db_column="observaciones")
    id_tipo_cliente = models.ForeignKey(Tipos_cliente, on_delete=models.PROTECT, db_column="id_tipo_cliente")
    consentimiento_datos = models.BooleanField(default=False, db_column="consentimiento_datos")
    fecha_consentimiento = models.DateTimeField(null=True, blank=True, db_column="fecha_consentimiento")
    estado = models.BooleanField(default=True, db_column="estado")
    version_fila = models.PositiveIntegerField(default=1, db_column="version_fila")

    class Meta:
        db_table = "Clientes"
        indexes = [
            models.Index(fields=["numero_telefono"], name="idx_cliente_telefono"),
            models.Index(fields=["correo"], name="idx_cliente_correo"),
            models.Index(fields=["documento"], name="idx_cliente_documento"),
            models.Index(fields=["nombre"], name="idx_cliente_nombre"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(consentimiento_datos=False) | models.Q(fecha_consentimiento__isnull=False),
                name="chk_consentimiento_fecha",
            ),
            models.UniqueConstraint(
                fields=["documento"],
                condition=~models.Q(documento=""),
                name="uq_cliente_documento_no_vacio",
            ),
        ]


FINALIDAD_MARKETING = "MARKETING_OFERTAS"
VERSION_TEXTO_PENDIENTE = "PENDIENTE_APROBACION_JURIDICA"


class ClienteAutorizacionMarketing(models.Model):
    """Autorización explícita para ofertas y marketing (épica 15 / P-01)."""

    id_autorizacion = models.BigAutoField(primary_key=True, db_column="id_autorizacion")
    id_cliente = models.ForeignKey(
        Clientes,
        on_delete=models.CASCADE,
        db_column="id_cliente",
        related_name="autorizaciones_marketing",
    )
    finalidad = models.CharField(max_length=40, default=FINALIDAD_MARKETING, db_column="finalidad")
    version_texto = models.CharField(
        max_length=80, default=VERSION_TEXTO_PENDIENTE, db_column="version_texto"
    )
    canal = models.CharField(max_length=30, default="whatsapp", db_column="canal")
    activa = models.BooleanField(default=True, db_column="activa")
    fecha_otorgamiento = models.DateTimeField(auto_now_add=True, db_column="fecha_otorgamiento")
    fecha_revocacion = models.DateTimeField(null=True, blank=True, db_column="fecha_revocacion")

    class Meta:
        db_table = "Cliente_autorizacion_marketing"
        indexes = [
            models.Index(fields=["id_cliente", "finalidad", "activa"], name="idx_cli_mkt_act"),
        ]
