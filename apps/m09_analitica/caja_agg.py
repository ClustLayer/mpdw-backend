"""Agregación de movimientos de caja para analítica."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from apps.m08_caja.models import (
    Ahorros,
    Entregas_dinero,
    Gastos_caja,
    Reportes_diarios,
    Transferencias_caja,
)
from apps.m09_analitica.buckets import bucket_key_for_day
from apps.m09_analitica.filtros import FiltrosAnalitica


def agregar_caja(
    filtros: FiltrosAnalitica,
    sedes: list[int] | None,
    keys: set[str],
) -> dict[str, Any]:
    rep_q = Reportes_diarios.objects.filter(
        fecha__gte=filtros.desde,
        fecha__lte=filtros.hasta,
    )
    if sedes:
        rep_q = rep_q.filter(id_sede_id__in=sedes)
    reporte_por_id = {r.id_reporte_diario: r for r in rep_q.only("id_reporte_diario", "fecha")}
    ids = list(reporte_por_id.keys())
    if not ids:
        zeros = dict.fromkeys(keys, 0.0)
        return {
            "gastos_b": zeros,
            "entregas_b": zeros,
            "transf_b": zeros,
            "ahorros_b": zeros,
            "gastos_cat": {},
            "total_gastos": 0.0,
            "total_entregas": 0.0,
            "total_transf": 0.0,
            "total_ahorros": 0.0,
        }

    gastos_b: dict[str, float] = defaultdict(float)
    entregas_b: dict[str, float] = defaultdict(float)
    transf_b: dict[str, float] = defaultdict(float)
    ahorros_b: dict[str, float] = defaultdict(float)
    gastos_cat: dict[str, float] = defaultdict(float)

    def _bk(rid: int) -> str | None:
        rep = reporte_por_id.get(rid)
        if not rep:
            return None
        bk = bucket_key_for_day(rep.fecha, filtros)
        return bk if bk in keys else None

    for g in Gastos_caja.objects.filter(id_reporte_diario_id__in=ids, anulado=False).select_related(
        "id_categoria"
    ):
        bk = _bk(g.id_reporte_diario_id)
        if not bk:
            continue
        v = float(g.valor)
        gastos_b[bk] += v
        cat = g.id_categoria.nombre if g.id_categoria_id else "Sin categoría"
        gastos_cat[cat] += v

    for e in Entregas_dinero.objects.filter(id_reporte_diario_id__in=ids, anulado=False):
        bk = _bk(e.id_reporte_diario_id)
        if bk:
            entregas_b[bk] += float(e.valor)

    for t in Transferencias_caja.objects.filter(id_reporte_diario_id__in=ids, anulado=False):
        bk = _bk(t.id_reporte_diario_id)
        if bk:
            transf_b[bk] += float(t.valor)

    for a in Ahorros.objects.filter(id_reporte_diario_id__in=ids, anulado=False):
        bk = _bk(a.id_reporte_diario_id)
        if bk:
            ahorros_b[bk] += float(a.valor)

    return {
        "gastos_b": dict(gastos_b),
        "entregas_b": dict(entregas_b),
        "transf_b": dict(transf_b),
        "ahorros_b": dict(ahorros_b),
        "gastos_cat": dict(gastos_cat),
        "total_gastos": sum(gastos_b.values()),
        "total_entregas": sum(entregas_b.values()),
        "total_transf": sum(transf_b.values()),
        "total_ahorros": sum(ahorros_b.values()),
    }


def _kpi_monto(valor: float) -> dict[str, Any]:
    return {"valor": valor, "estado": "disponible"}


def _kpi_pct(porcentaje: float | None) -> dict[str, Any]:
    return {"porcentaje": porcentaje, "valor": porcentaje, "estado": "disponible"}
