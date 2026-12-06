"""Plantillas de respuesta vacía o sin procesar."""

from __future__ import annotations

from typing import Any

from django.utils import timezone

from apps.m09_analitica.constants import CONTRACT_VERSION, EMPTY_SIN_PROCESAR_ESTADO
from apps.m09_analitica.filtros import FiltrosAnalitica, hoy_bogota


def _modulo_pendiente() -> dict[str, str]:
    return {"estado": "pendiente_modulo", "mensaje": "Pendiente de integración del módulo operativo."}


def _margen_pendiente() -> dict[str, Any]:
    return {
        "estado": "pendiente_etl",
        "valor": None,
        "porcentaje": None,
        "mensaje": "El margen se calculará desde el kardex en la ejecución 2 (ETL).",
    }


def sitio_bloqueado() -> dict[str, Any]:
    return {
        "estado": "bloqueado",
        "mensaje": "Seguimiento del sitio pendiente de aprobación D-02.",
        "visitas": None,
        "clicsWhatsappCarrito": None,
        "clicsWhatsappPromociones": None,
        "visitasPorMes": [],
        "promoClics": [],
    }


def sin_procesar(filtros: FiltrosAnalitica) -> dict[str, Any]:
    return esqueleto_reporte(filtros, estado=EMPTY_SIN_PROCESAR_ESTADO, generated_at=None)


def esqueleto_reporte(
    filtros: FiltrosAnalitica,
    *,
    estado: str,
    generated_at: str | None,
    fuente: str = "oltp",
) -> dict[str, Any]:
    hoy = hoy_bogota()
    parcial = filtros.hasta >= hoy
    leyenda = f"Datos hasta {timezone.now().astimezone().strftime('%Y-%m-%d %H:%M')} (America/Bogota)."
    if parcial and estado == "listo":
        leyenda += " El día en curso es parcial y se excluye de comparaciones mes a mes."
    buckets: list[dict[str, Any]] = []
    return {
        "estado": estado,
        "meta": {
            "generatedAt": generated_at,
            "fuente": fuente,
            "fechaDatosHasta": filtros.hasta.isoformat(),
            "parcial": parcial,
            "leyenda": leyenda,
            "filtros": filtros.to_dict(),
            "modo": "mensual" if filtros.mensual else "periodo",
            "contractVersion": CONTRACT_VERSION,
        },
        "kpis": {
            "ventasNetas": {"valor": 0 if estado == "listo" else None, "estado": estado},
            "ticketPromedio": {"valor": None, "estado": estado},
            "promedioMensual": {"valor": 0 if estado == "listo" else None, "estado": estado},
            "gastos": _modulo_pendiente(),
            "entregas": _modulo_pendiente(),
            "transferencias": _modulo_pendiente(),
            "ahorros": _modulo_pendiente(),
            "margen": _margen_pendiente(),
            "ratioGastos": _modulo_pendiente(),
            "cambioVentasPct": None,
            "cambioGastosPct": None,
        },
        "buckets": buckets,
        "tablaMensual": [],
        "graficos": {
            "ventasPorPeriodo": [],
            "gastosPorPeriodo": [],
            "cambioPct": [],
            "gastosPorCategoria": [],
            "unidadesPorCategoria": [],
            "topProductos": [],
            "bottomProductos": [],
            "miniCategorias": [],
            "heatmapDiaHora": [],
        },
        "sitio": sitio_bloqueado() if estado != "listo" else sitio_bloqueado(),
        "inventario": {
            "unidadesEnStock": 0 if estado == "listo" else None,
            "bajoMinimo": 0 if estado == "listo" else None,
            "entradasSalidas": [],
            "bajoMinimoTop": [],
            "rotacionTop": [],
            "quiebres": [],
            "sinRotacion": [],
        },
        "devoluciones": {"estado": "disponible" if estado == "listo" else "pendiente", "conteo": 0, "valor": 0, "porMes": [], "topProductos": []},
        "artisticos": {"valor": 0, "unidades": 0, "facturas": 0, "porMes": [], "top": [], "bottom": []},
        "clientes": {"estado": "disponible" if estado == "listo" else "pendiente", "activosMes": 0, "nuevosMes": 0, "pctAnonimas": 0, "retencion": [], "rfm": [], "top": []},
        "caja": _modulo_pendiente(),
        "domicilios": _modulo_pendiente(),
        "facturacion": _modulo_pendiente(),
        "eventos": [],
    }