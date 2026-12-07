"""Persistencia de caché de reportes y cuota de procesamiento."""

from __future__ import annotations

from django.db import models


class RptResultado(models.Model):
    id = models.BigAutoField(primary_key=True)
    clave = models.CharField(max_length=64, unique=True, db_index=True)
    filtros_json = models.JSONField()
    payload_json = models.JSONField()
    generado_en = models.DateTimeField(auto_now_add=True)
    fuente = models.CharField(max_length=8, default="oltp")
    fecha_datos_hasta = models.DateField()
    contract_version = models.CharField(max_length=32)

    class Meta:
        db_table = "rpt_resultado"
        indexes = [models.Index(fields=["generado_en"])]

    def __str__(self) -> str:
        return f"rpt:{self.clave[:12]}…"


class RptCuotaProcesar(models.Model):
    fecha_bogota = models.DateField(unique=True)
    usos = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "rpt_cuota_procesar"

    def __str__(self) -> str:
        return f"{self.fecha_bogota}: {self.usos}/{3}"
