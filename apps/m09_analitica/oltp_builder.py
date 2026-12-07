"""Construcción del reporte desde OLTP (sin margen kardex)."""

from __future__ import annotations

import os
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from django.db import connection
from django.utils import timezone

from apps.m03_catalogo.models import Productos, Tipos_producto
from apps.m04_inventario.models import Inventarios, Movimientos_inventario
from apps.m06_ventas.models import Facturas
from apps.m09_analitica.buckets import bucket_key_for_day, make_buckets
from apps.m09_analitica.caja_agg import _kpi_monto, _kpi_pct, agregar_caja
from apps.m09_analitica.constants import STATEMENT_TIMEOUT_MS
from apps.m09_analitica.empty_payload import esqueleto_reporte
from apps.m09_analitica.filtros import (
    FiltrosAnalitica,
    fin_dia_bogota,
    hoy_bogota,
    inicio_dia_bogota,
)
from apps.m09_analitica.mongo_site import cargar_sitio
from apps.m11_eventos.models import Eventos_novedades

_ESTADOS_VENTA = ("EMITIDA", "DEVOLUCION_PARCIAL")


def _with_timeout() -> None:
    if connection.vendor == "postgresql":
        ms = int(os.environ.get("ANALYTICS_STATEMENT_TIMEOUT_MS", STATEMENT_TIMEOUT_MS))
        connection.cursor().execute(f"SET LOCAL statement_timeout = '{ms}ms';")


def _float(v: Decimal | float | int) -> float:
    return float(v or 0)


def construir_reporte_oltp(filtros: FiltrosAnalitica, sedes: list[int] | None) -> dict[str, Any]:
    _with_timeout()
    base = esqueleto_reporte(filtros, estado="listo", generated_at=timezone.now().isoformat())
    buckets = make_buckets(filtros)
    base["buckets"] = [
        {**b, "eventos": []} for b in buckets
    ]
    hoy = hoy_bogota()
    keys = {b["clave"] for b in buckets}
    ventas_b: dict[str, float] = defaultdict(float)
    n_fact_b: dict[str, int] = defaultdict(int)
    units_p: dict[int, float] = defaultdict(float)
    units_cat: dict[str, float] = defaultdict(float)
    tipos_sin_venta = {
        t.id_tipo_producto: t
        for t in Tipos_producto.objects.filter(estado=True, afecta_venta_diaria=False).only(
            "id_tipo_producto", "nombre"
        )
    }
    excl_acc: dict[int, dict[str, Any]] = {
        tid: {
            "referencia": (t.nombre or f"Tipo {tid}").strip(),
            "valor": 0.0,
            "unidades": 0,
            "facturas": set(),
            "val_b": defaultdict(float),
            "u_b": defaultdict(int),
            "units_p": defaultdict(float),
        }
        for tid, t in tipos_sin_venta.items()
    }
    ret_val_b: dict[str, float] = defaultdict(float)
    ret_cnt_b: dict[str, int] = defaultdict(int)
    ret_units_p: dict[int, float] = defaultdict(float)
    heatmap: dict[str, int] = defaultdict(int)
    costo_b: dict[str, float] = defaultdict(float)
    entradas_b: dict[str, float] = defaultdict(float)
    salidas_b: dict[str, float] = defaultdict(float)
    total_costo = 0.0
    prod_cache: dict[int, Productos | None] = {}
    total_ventas = 0.0
    n_ventas = 0
    total_art = 0.0
    art_units = 0
    art_invoices = 0

    fa_q = Facturas.objects.filter(
        estado__in=_ESTADOS_VENTA,
        fecha_hora__gte=inicio_dia_bogota(filtros.desde),
        fecha_hora__lte=fin_dia_bogota(filtros.hasta),
    )
    if sedes:
        fa_q = fa_q.filter(id_sede_id__in=sedes)

    for f in fa_q.prefetch_related(
        "detalles__id_producto__id_tipo_producto",
        "devoluciones__lineas__id_detalle_factura__id_producto__id_tipo_producto",
    ).iterator(chunk_size=200):
        dia = timezone.localtime(f.fecha_hora).date()
        bk = bucket_key_for_day(dia, filtros)
        if bk not in keys:
            continue
        excluir_comparacion = dia >= hoy
        rep = 0.0
        tipos_fac_sin_venta: set[int] = set()
        for d in f.detalles.all():
            tipo = d.id_producto.id_tipo_producto
            afecta = tipo.afecta_venta_diaria if tipo else True
            sub = _float(d.subtotal)
            if afecta:
                rep += sub
                qty = _float(d.cantidad)
                units_p[d.id_producto_id] += qty
                if not excluir_comparacion:
                    salidas_b[bk] += qty
                cat_obj = getattr(d.id_producto, "id_categoria", None)
                cat = cat_obj.nombre if cat_obj else "Sin categoría"
                units_cat[cat] += qty
                cu = _float(d.costo_unitario)
                cst = cu * qty
                costo_b[bk] += cst
                total_costo += cst
            elif tipo and tipo.id_tipo_producto in excl_acc:
                tid = tipo.id_tipo_producto
                acc = excl_acc[tid]
                qty_i = int(_float(d.cantidad))
                acc["valor"] += sub
                acc["unidades"] += qty_i
                acc["val_b"][bk] += sub
                acc["u_b"][bk] += qty_i
                acc["units_p"][d.id_producto_id] += _float(d.cantidad)
                tipos_fac_sin_venta.add(tid)
                total_art += sub
                art_units += qty_i
            if not excluir_comparacion:
                hora = timezone.localtime(f.fecha_hora).hour
                heatmap[f"{dia.isoweekday()}-{hora}"] += 1
        if tipos_fac_sin_venta:
            art_invoices += 1
        for tid in tipos_fac_sin_venta:
            excl_acc[tid]["facturas"].add(f.id_factura)
        if rep > 0:
            ventas_b[bk] += rep
            n_fact_b[bk] += 1
            total_ventas += rep
            n_ventas += 1
        for dev in f.devoluciones.all():
            ddev = timezone.localtime(dev.fecha_hora).date()
            dbk = bucket_key_for_day(ddev, filtros)
            if dbk not in keys:
                continue
            for ln in dev.lineas.all():
                det = ln.id_detalle_factura
                tipo = det.id_producto.id_tipo_producto
                if tipo and not tipo.afecta_venta_diaria:
                    continue
                val = _float(ln.valor)
                ventas_b[dbk] -= val
                total_ventas -= val
                ret_val_b[dbk] += val
                ret_cnt_b[dbk] += 1
                ret_units_p[det.id_producto_id] += _float(ln.cantidad)
                units_p[det.id_producto_id] -= _float(ln.cantidad)

    # inventario movimientos
    mov_q = Movimientos_inventario.objects.filter(
        fecha_hora__gte=inicio_dia_bogota(filtros.desde),
        fecha_hora__lte=fin_dia_bogota(filtros.hasta),
    )
    if sedes:
        mov_q = mov_q.filter(id_inventario__id_sede_id__in=sedes)
    for m in mov_q.iterator(chunk_size=300):
        dia = timezone.localtime(m.fecha_hora).date()
        bk = bucket_key_for_day(dia, filtros)
        if bk not in keys:
            continue
        t = m.tipo_movimiento
        q = abs(_float(m.cantidad))
        if t in ("entrada_compra", "ajuste_positivo"):
            entradas_b[bk] += q
        elif t in ("ajuste_negativo", "merma"):
            salidas_b[bk] += q

    # stock
    from django.db.models import Sum as DjSum

    inv_q = Inventarios.objects.filter(id_producto__estado=True)
    if sedes:
        inv_q = inv_q.filter(id_sede_id__in=sedes)
    stock_by_prod: dict[int, float] = {
        int(row["id_producto_id"]): _float(row["total"])
        for row in inv_q.values("id_producto_id").annotate(total=DjSum("cantidad_actual"))
    }

    activos = Productos.objects.filter(estado=True, inventario_habilitado=True).select_related(
        "id_tipo_producto"
    )
    below: list[dict[str, Any]] = []
    total_units = 0.0
    tracked = 0
    for p in activos:
        tipo = p.id_tipo_producto
        if tipo and not tipo.afecta_venta_diaria:
            continue
        tracked += 1
        st = stock_by_prod.get(p.id_producto, 0)
        total_units += st
        if p.stock_minimo > 0 and st < p.stock_minimo:
            below.append(
                {
                    "etiqueta": p.nombre[:56] or f"Producto #{p.id_producto}",
                    "nombre": p.nombre,
                    "valor": st,
                    "stock": st,
                    "minimo": p.stock_minimo,
                }
            )
    below.sort(key=lambda x: (x["minimo"] - x["valor"]), reverse=True)

    ranked = sorted(
        [(pid, q) for pid, q in units_p.items() if q > 0],
        key=lambda x: x[1],
        reverse=True,
    )
    def _nombre_producto(pid: int) -> str:
        if pid not in prod_cache:
            prod_cache[pid] = Productos.objects.filter(pk=pid).only("nombre", "codigo_producto").first()
        p = prod_cache.get(pid)
        if not p:
            return f"SKU-{pid}"
        nombre = (p.nombre or p.codigo_producto or f"SKU-{pid}")[:56]
        return nombre

    def bar_items(items: list[tuple[int, float]], n: int, asc: bool = False) -> list[dict]:
        rows = sorted(items, key=lambda x: x[1], reverse=not asc)[:n]
        if asc:
            rows = sorted(items, key=lambda x: x[1])[:n]
        return [{"etiqueta": _nombre_producto(pid), "valor": q} for pid, q in rows]

    top10 = bar_items(ranked, 10)
    bottom10 = bar_items(ranked, 10, asc=True)
    cat_bars = sorted(units_cat.items(), key=lambda x: x[1], reverse=True)[:10]
    mini = []
    prod_cat: dict[int, str] = {}
    for p in Productos.objects.filter(id_producto__in=list(units_p.keys())).select_related(
        "id_categoria"
    ):
        cat = p.id_categoria
        prod_cat[p.id_producto] = cat.nombre if cat is not None else "Sin categoría"
    for cat, u in sorted(units_cat.items(), key=lambda x: x[1], reverse=True)[:6]:
        items_cat = [(pid, q) for pid, q in units_p.items() if q > 0 and prod_cat.get(pid) == cat]
        mini.append({"categoria": cat, "unidades": u, "items": bar_items(items_cat, 6)})

    # eventos clave
    evs = []
    for e in Eventos_novedades.objects.filter(importancia_clave=True, estado=True):
        fi = timezone.localtime(e.fecha_inicio).date()
        ff = timezone.localtime(e.fecha_fin).date() if e.fecha_fin else fi
        if fi <= filtros.hasta and ff >= filtros.desde:
            evs.append(
                {
                    "nombre": e.titulo,
                    "importancia": "clave",
                    "desde": fi.isoformat(),
                    "hasta": ff.isoformat(),
                }
            )
            for b in base["buckets"]:
                bd = date.fromisoformat(b["desde"])
                bh = date.fromisoformat(b["hasta"])
                if fi <= bh and ff >= bd:
                    b["eventos"].append(e.titulo)

    caja = agregar_caja(filtros, sedes, keys)
    gastos_b = caja["gastos_b"]
    total_gastos = caja["total_gastos"]

    # tabla y gráficos ventas
    tabla = []
    cambio = []
    ventas_series = []
    gastos_series = []
    prev_v: float | None = None
    prev_g: float | None = None
    for b in buckets:
        k = b["clave"]
        v = ventas_b.get(k, 0.0)
        n = n_fact_b.get(k, 0)
        g = gastos_b.get(k, 0.0)
        ent = caja["entregas_b"].get(k, 0.0)
        trf = caja["transf_b"].get(k, 0.0)
        aho = caja["ahorros_b"].get(k, 0.0)
        costo = costo_b.get(k, 0.0)
        ticket = v / n if n else None
        margen = ((v - costo - g) / v * 100) if v > 0 else None
        ratio = (g / v * 100) if v > 0 else None
        ventas_series.append({"etiqueta": b["etiqueta"], "valor": v, "evento": bool(b.get("eventos"))})
        gastos_series.append({"etiqueta": b["etiqueta"], "valor": g, "evento": bool(b.get("eventos"))})
        fila = {
            "bucket": b["etiqueta"],
            "ventas": v,
            "numero": n,
            "ticket": ticket,
            "gastos": g,
            "entregas": ent,
            "transferencias": trf,
            "ahorros": aho,
            "margen": margen,
            "ratioGastos": ratio,
            "eventos": b.get("eventos", []),
        }
        tabla.append(fila)
        cv = None
        if prev_v is not None and prev_v > 0:
            cv = ((v - prev_v) / prev_v) * 100
        cg = None
        if prev_g is not None and prev_g > 0:
            cg = ((g - prev_g) / prev_g) * 100
        cambio.append(
            {
                "etiqueta": b["etiqueta"],
                "ventasPct": cv,
                "gastosPct": cg,
                "evento": bool(b.get("eventos")),
            }
        )
        prev_v = v
        prev_g = g

    avg_monthly = total_ventas / max(1, len(buckets))
    margen_total = (
        ((total_ventas - total_costo - total_gastos) / total_ventas * 100) if total_ventas > 0 else None
    )
    ratio_total = (total_gastos / total_ventas * 100) if total_ventas > 0 else None
    base["kpis"] = {
        "ventasNetas": _kpi_monto(total_ventas),
        "ticketPromedio": _kpi_monto(total_ventas / n_ventas if n_ventas else 0),
        "promedioMensual": _kpi_monto(avg_monthly),
        "gastos": _kpi_monto(total_gastos),
        "entregas": _kpi_monto(caja["total_entregas"]),
        "transferencias": _kpi_monto(caja["total_transf"]),
        "ahorros": _kpi_monto(caja["total_ahorros"]),
        "margen": _kpi_pct(margen_total),
        "ratioGastos": _kpi_pct(ratio_total),
        "cambioVentasPct": cambio[-1]["ventasPct"] if cambio else None,
        "cambioGastosPct": cambio[-1]["gastosPct"] if cambio else None,
    }
    base["tablaMensual"] = tabla
    base["graficos"]["ventasPorPeriodo"] = ventas_series
    base["graficos"]["gastosPorPeriodo"] = gastos_series
    base["graficos"]["gastosPorCategoria"] = [
        {"etiqueta": k, "valor": v}
        for k, v in sorted(caja["gastos_cat"].items(), key=lambda x: x[1], reverse=True)
    ]
    base["graficos"]["unidadesPorCategoria"] = [
        {"etiqueta": k, "valor": v} for k, v in cat_bars
    ]
    base["graficos"]["topProductos"] = top10
    base["graficos"]["bottomProductos"] = bottom10
    base["graficos"]["miniCategorias"] = mini
    base["graficos"]["cambioPct"] = cambio
    base["graficos"]["heatmapDiaHora"] = [
        {"dia": int(k.split("-")[0]), "hora": int(k.split("-")[1]), "valor": v}
        for k, v in heatmap.items()
    ]
    base["devoluciones"] = {
        "estado": "disponible",
        "conteo": sum(ret_cnt_b.values()),
        "valor": sum(ret_val_b.values()),
        "porMes": [
            {"etiqueta": b["etiqueta"], "valor": ret_val_b.get(b["clave"], 0)} for b in buckets
        ],
        "topProductos": bar_items(
            [(pid, q) for pid, q in ret_units_p.items() if q > 0],
            5,
        ),
    }
    tipos_excluidos_venta: list[dict[str, Any]] = []
    all_excl_units: dict[int, float] = defaultdict(float)
    for tid, acc in excl_acc.items():
        if acc["valor"] <= 0 and acc["unidades"] <= 0:
            continue
        ref = acc["referencia"].upper()
        for pid, q in acc["units_p"].items():
            if q > 0:
                all_excl_units[pid] += q
        tipos_excluidos_venta.append(
            {
                "id_tipo_producto": tid,
                "referencia": ref,
                "titulo": f"PRODUCTOS {ref}",
                "valor": acc["valor"],
                "unidades": acc["unidades"],
                "facturas": len(acc["facturas"]),
                "porMes": [
                    {
                        "etiqueta": b["etiqueta"],
                        "valor": acc["val_b"].get(b["clave"], 0),
                        "unidades": acc["u_b"].get(b["clave"], 0),
                    }
                    for b in buckets
                ],
                "top": bar_items([(pid, q) for pid, q in acc["units_p"].items() if q > 0], 10),
                "bottom": bar_items([(pid, q) for pid, q in acc["units_p"].items() if q > 0], 10, asc=True),
            }
        )
    tipos_excluidos_venta.sort(key=lambda x: x["referencia"])
    base["tipos_excluidos_venta"] = tipos_excluidos_venta
    base["artisticos"] = {
        "valor": total_art,
        "unidades": art_units,
        "facturas": art_invoices,
        "porMes": [
            {
                "etiqueta": b["etiqueta"],
                "valor": sum(s["val_b"].get(b["clave"], 0) for s in excl_acc.values()),
                "unidades": sum(s["u_b"].get(b["clave"], 0) for s in excl_acc.values()),
            }
            for b in buckets
        ],
        "top": bar_items([(pid, q) for pid, q in all_excl_units.items() if q > 0], 10),
        "bottom": bar_items([(pid, q) for pid, q in all_excl_units.items() if q > 0], 10, asc=True),
    }
    base["inventario"] = {
        "unidadesEnStock": total_units,
        "bajoMinimo": len(below),
        "entradasSalidas": [
            {
                "etiqueta": b["etiqueta"],
                "entradas": entradas_b.get(b["clave"], 0),
                "salidas": salidas_b.get(b["clave"], 0),
            }
            for b in buckets
        ],
        "bajoMinimoTop": below[:8],
        "rotacionTop": [
            {
                "etiqueta": _nombre_producto(pid),
                "vendidas": q,
                "stock": stock_by_prod.get(pid, 0),
            }
            for pid, q in ranked[:5]
        ],
        "quiebres": [],
        "sinRotacion": [],
    }
    base["eventos"] = evs
    base["sitio"] = cargar_sitio(filtros)
    base["clientes"]["estado"] = "disponible"
    base["caja"] = {"estado": "disponible"}
    base["domicilios"] = {"estado": "disponible", "conteo": 0}
    base["facturacion"] = {"estado": "disponible"}
    base["meta"]["generatedAt"] = timezone.now().isoformat()
    return base
