"""Agregaciones Mongo (colección interacciones) — sin campo usuario."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from apps.m13_plataforma.observability.constants import COLECCION_INTERACCIONES
from apps.m13_plataforma.observability.mongo_client import build_store


def agregar_sitio(desde: datetime, hasta: datetime) -> dict[str, Any]:
    store = build_store("MONGODB_INTERACTIONS_URI") or build_store("MONGODB_GENERAL_URI")
    if not store:
        raise RuntimeError("mongo_unavailable")
    match = {
        "fecha_hora": {"$gte": desde.isoformat(), "$lte": hasta.isoformat()},
        "boton": {"$in": ["page_view", "whatsapp_cart", "whatsapp_promo"]},
    }
    pipeline: list[dict[str, Any]] = [
        {"$match": match},
        {"$group": {"_id": "$boton", "total": {"$sum": 1}}},
    ]
    counts = {
        row["_id"]: row["total"]
        for row in store.aggregate(COLECCION_INTERACCIONES, pipeline)
    }
    promo_pipe: list[dict[str, Any]] = [
        {"$match": {**match, "boton": "whatsapp_promo"}},
        {"$group": {"_id": "$id_promocion", "total": {"$sum": 1}}},
        {"$sort": {"total": -1}},
        {"$limit": 20},
    ]
    promo = [
        {"etiqueta": f"Promoción {row['_id']}", "valor": row["total"]}
        for row in store.aggregate(COLECCION_INTERACCIONES, promo_pipe)
        if row.get("_id") is not None
    ]
    mes_pipe: list[dict[str, Any]] = [
        {"$match": {**match, "boton": "page_view"}},
        {"$project": {"ym": {"$substr": ["$fecha_hora", 0, 7]}}},
        {"$group": {"_id": "$ym", "total": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
    ]
    visitas_mes = [
        {"etiqueta": _mes_label(row["_id"]), "valor": row["total"]}
        for row in store.aggregate(COLECCION_INTERACCIONES, mes_pipe)
        if row.get("_id")
    ]
    return {
        "estado": "activo",
        "visitas": counts.get("page_view", 0),
        "clicsWhatsappCarrito": counts.get("whatsapp_cart", 0),
        "clicsWhatsappPromociones": counts.get("whatsapp_promo", 0),
        "visitasPorMes": visitas_mes,
        "promoClics": promo,
    }


def _mes_label(ym: str) -> str:
    meses = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    try:
        y, m = ym.split("-")
        return f"{meses[int(m) - 1]} {y[2:]}"
    except (ValueError, IndexError):
        return ym
