"""Plantillas de respuesta vacía o sin procesar."""

from __future__ import annotations

from typing import Any

from django.utils import timezone

from apps.m09_analitica.constants import CONTRACT_VERSION, EMPTY_SIN_PROCESAR_ESTADO
from apps.m09_analitica.filtros import FiltrosAnalitica, hoy_bogota


def _kpi_cero() -> dict[str, Any]:
    return {"valor": 0, "estado": "disponible"}


def _margen_cero() -> dict[str, Any]:
    return {"estado": "disponible", "valor": 0, "porcentaje": 0}


def _sitio_cero() -> dict[str, Any]:
    return {
        "estado": "activo",
        "visitas": 0,
        "clicsWhatsappCarrito": 0,
        "clicsWhatsappPromociones": 0,
        "visitasPorMes": [],
        "promoClics": [],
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
            "gastos": _kpi_cero() if estado == "listo" else {"estado": estado, "valor": None},
            "entregas": _kpi_cero() if estado == "listo" else {"estado": estado, "valor": None},
            "transferencias": _kpi_cero() if estado == "listo" else {"estado": estado, "valor": None},
            "ahorros": _kpi_cero() if estado == "listo" else {"estado": estado, "valor": None},
            "margen": _margen_cero() if estado == "listo" else {"estado": estado, "valor": None},
            "ratioGastos": _margen_cero() if estado == "listo" else {"estado": estado, "valor": None},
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
        "sitio": sitio_bloqueado() if estado != "listo" else _sitio_cero(),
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
        "tipos_excluidos_venta": [],
        "clientes": {"estado": "disponible" if estado == "listo" else "pendiente", "activosMes": 0, "nuevosMes": 0, "pctAnonimas": 0, "retencion": [], "rfm": [], "top": []},
        "caja": {"estado": "disponible" if estado == "listo" else estado},
        "domicilios": {"estado": "disponible" if estado == "listo" else estado, "conteo": 0},
        "facturacion": {"estado": "disponible" if estado == "listo" else estado},
        "eventos": [],
    }
