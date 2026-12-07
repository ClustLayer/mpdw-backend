"""Cuota diaria de procesamiento (Bogotá)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from apps.m09_analitica.constants import BOGOTA_TZ, PROCESAR_CUOTA_DIARIA_DEFAULT
from apps.m09_analitica.filtros import hoy_bogota
from apps.m09_analitica.models import RptCuotaProcesar

_TZ = ZoneInfo(BOGOTA_TZ)


def limite_cuota_diaria() -> int | None:
    """
    Límite de procesos por día (Bogotá).
    None = ilimitado (p. ej. ANALYTICS_PROCESAR_CUOTA_DIARIA=0 en local).
    """
    raw = os.environ.get(
        "ANALYTICS_PROCESAR_CUOTA_DIARIA",
        os.environ.get("ANALYTICS_PROCESAR_CUOTA", str(PROCESAR_CUOTA_DIARIA_DEFAULT)),
    )
    try:
        n = int(str(raw).strip())
    except (TypeError, ValueError):
        n = PROCESAR_CUOTA_DIARIA_DEFAULT
    if n <= 0:
        return None
    return n


def _segundos_hasta_medianoche_bogota() -> int:
    now = timezone.now().astimezone(_TZ)
    manana = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((manana - now).total_seconds()))


@transaction.atomic
def consumir_cuota_procesar() -> tuple[bool, int, int | None]:
    """
    Intenta consumir un uso de cuota.
    Returns: (ok, usos_restantes_hoy, retry_after_seconds si rechazado)
    """
    limite = limite_cuota_diaria()
    if limite is None:
        return True, 999_999, None

    hoy = hoy_bogota()
    row, _ = RptCuotaProcesar.objects.select_for_update().get_or_create(
        fecha_bogota=hoy, defaults={"usos": 0}
    )
    if row.usos >= limite:
        return False, 0, _segundos_hasta_medianoche_bogota()
    row.usos += 1
    row.save(update_fields=["usos"])
    restantes = max(0, limite - row.usos)
    return True, restantes, None


def usos_restantes_hoy() -> int:
    limite = limite_cuota_diaria()
    if limite is None:
        return 999_999
    hoy = hoy_bogota()
    row = RptCuotaProcesar.objects.filter(fecha_bogota=hoy).first()
    usos = row.usos if row else 0
    return max(0, limite - usos)