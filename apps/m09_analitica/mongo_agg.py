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
    pipeline = [
        {"$match": match},
        {"$group": {"_id": "$boton", "total": {"$sum": 1}}},
    ]
    counts = {
        row["_id"]: row["total"]
        for row in store.aggregate(COLECCION_INTERACCIONES, pipeline)
    }
    promo_pipe = [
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
    return {
        "estado": "activo",
        "visitas": counts.get("page_view", 0),
        "clicsWhatsappCarrito": counts.get("whatsapp_cart", 0),
        "clicsWhatsappPromociones": counts.get("whatsapp_promo", 0),
        "visitasPorMes": [],
        "promoClics": promo,
    }