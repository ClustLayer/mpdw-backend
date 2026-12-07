"""Lectura y escritura de caché de reportes."""

from __future__ import annotations

from typing import Any

from apps.m09_analitica.constants import CONTRACT_VERSION
from apps.m09_analitica.filtros import FiltrosAnalitica, clave_cache
from apps.m09_analitica.models import RptResultado


def guardar_reporte(
    filtros: FiltrosAnalitica,
    payload: dict[str, Any],
    *,
    fuente: str,
    fecha_datos_hasta,
) -> None:
    key = clave_cache(filtros)
    RptResultado.objects.filter(clave=key).delete()
    RptResultado.objects.create(
        clave=key,
        filtros_json=filtros.to_dict(),
        payload_json=payload,
        fuente=fuente,
        fecha_datos_hasta=fecha_datos_hasta,
        contract_version=CONTRACT_VERSION,
    )


def leer_reporte(filtros: FiltrosAnalitica) -> dict[str, Any] | None:
    key = clave_cache(filtros)
    row = RptResultado.objects.filter(clave=key, contract_version=CONTRACT_VERSION).first()
    if not row:
        return None
    out = dict(row.payload_json)
    out.setdefault("estado", "listo")
    return out


def borrar_reporte(filtros: FiltrosAnalitica) -> bool:
    key = clave_cache(filtros)
    n, _ = RptResultado.objects.filter(clave=key).delete()
    return n > 0


def borrar_todos_reportes() -> int:
    n, _ = RptResultado.objects.all().delete()
    return n
