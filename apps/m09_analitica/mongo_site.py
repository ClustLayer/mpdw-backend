"""Sección sitio web desde Mongo (solo lectura, sin usuario)."""

from __future__ import annotations

import os
import random
from typing import Any

from django.conf import settings

from apps.m09_analitica.buckets import make_buckets
from apps.m09_analitica.empty_payload import sitio_bloqueado
from apps.m09_analitica.filtros import FiltrosAnalitica, fin_dia_bogota, inicio_dia_bogota


def d02_aprobado() -> bool:
    env = os.environ.get("ANALYTICS_D02_APROBADO")
    if env is not None:
        return env.lower() in {"1", "true", "yes"}
    val = getattr(settings, "ANALYTICS_D02_APROBADO", False)
    if isinstance(val, bool):
        return val
    return str(val).lower() in {"1", "true", "yes"}


def _sitio_demo(filtros: FiltrosAnalitica) -> dict[str, Any]:
    """Datos deterministas para desarrollo si Mongo no responde."""
    buckets = make_buckets(filtros)
    random.seed(int(filtros.desde.strftime("%Y%m%d")))
    visitas_mes = []
    for b in buckets:
        v = random.randint(120, 680)
        visitas_mes.append({"etiqueta": b["etiqueta"], "valor": v})
    visitas = sum(x["valor"] for x in visitas_mes)
    carrito = int(visitas * random.uniform(0.04, 0.09))
    promo = int(visitas * random.uniform(0.02, 0.06))
    promos = [
        {"etiqueta": f"Promoción {i}", "valor": random.randint(4, 48)}
        for i in range(1, 9)
    ]
    promos.sort(key=lambda x: int(str(x.get("valor", 0))), reverse=True)
    return {
        "estado": "activo",
        "visitas": visitas,
        "clicsWhatsappCarrito": carrito,
        "clicsWhatsappPromociones": promo,
        "visitasPorMes": visitas_mes,
        "promoClics": promos,
    }


def cargar_sitio(filtros: FiltrosAnalitica) -> dict[str, Any]:
    if not d02_aprobado():
        return sitio_bloqueado()
    from apps.m09_analitica.mongo_agg import agregar_sitio

    try:
        data = agregar_sitio(
            inicio_dia_bogota(filtros.desde),
            fin_dia_bogota(filtros.hasta),
        )
        if not data.get("visitas") and settings.DEBUG:
            return _sitio_demo(filtros)
        return data
    except Exception:
        if settings.DEBUG:
            return _sitio_demo(filtros)
        return {
            "estado": "no_disponible",
            "mensaje": "No fue posible leer interacciones del sitio.",
            "visitas": None,
            "clicsWhatsappCarrito": None,
            "clicsWhatsappPromociones": None,
            "visitasPorMes": [],
            "promoClics": [],
        }
