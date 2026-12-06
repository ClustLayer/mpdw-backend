"""Sección sitio web desde Mongo (solo lectura, sin usuario)."""

from __future__ import annotations

import os
from typing import Any

from django.conf import settings

from apps.m09_analitica.empty_payload import sitio_bloqueado
from apps.m09_analitica.filtros import FiltrosAnalitica, fin_dia_bogota, inicio_dia_bogota


def d02_aprobado() -> bool:
    return os.environ.get(
        "ANALYTICS_D02_APROBADO",
        getattr(settings, "ANALYTICS_D02_APROBADO", "false"),
    ).lower() in {"1", "true", "yes"}


def cargar_sitio(filtros: FiltrosAnalitica) -> dict[str, Any]:
    if not d02_aprobado():
        return sitio_bloqueado()
    from apps.m09_analitica.mongo_agg import agregar_sitio

    try:
        return agregar_sitio(
            inicio_dia_bogota(filtros.desde),
            fin_dia_bogota(filtros.hasta),
        )
    except Exception:
        return {
            "estado": "no_disponible",
            "mensaje": "No fue posible leer interacciones del sitio.",
            "visitas": None,
            "clicsWhatsappCarrito": None,
            "clicsWhatsappPromociones": None,
            "visitasPorMes": [],
            "promoClics": [],
        }