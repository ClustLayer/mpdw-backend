"""PDF del reporte (estilo demo) vía HTML + xhtml2pdf."""

from __future__ import annotations

import html
import io
import logging
from typing import Any

logger = logging.getLogger(__name__)


def _esc(s: Any) -> str:
    return html.escape("" if s is None else str(s))


def _cop(n: float | int | None) -> str:
    if n is None:
        return "—"
    v = round(float(n))
    return f"${v:,.0f}".replace(",", ".")


def _num(n: float | int | None) -> str:
    if n is None:
        return "—"
    if isinstance(n, list | dict):
        return "—"
    try:
        return f"{round(float(n)):,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def _pct_cell(v: dict[str, Any] | float | int | None) -> str:
    if isinstance(v, dict):
        if v.get("estado") not in (None, "disponible"):
            return _esc(v.get("mensaje") or v.get("estado"))
        p = v.get("porcentaje")
        if p is None:
            p = v.get("valor")
    else:
        p = v
    if p is None:
        return "—"
    return f"{float(p):.1f}".replace(".", ",") + "%"


def _kpi_money(v: Any) -> str:
    if isinstance(v, dict):
        if v.get("estado") not in (None, "disponible"):
            return _esc(v.get("mensaje") or "—")
        return _cop(v.get("valor"))
    return _cop(v)


def _rows_kv(items: list[dict[str, Any]] | None, limit: int = 8) -> str:
    if not items:
        return '<p class="muted">Sin datos en el periodo.</p>'
    out = ['<table class="bars"><tbody>']
    for it in items[:limit]:
        k = _esc(it.get("etiqueta") or it.get("k") or "")
        val = it.get("valor", it.get("v", 0))
        out.append(f"<tr><td>{k}</td><td class='r'>{_num(val)}</td></tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _entradas_salidas_tabla(rows: list[dict[str, Any]] | None) -> str:
    if not rows:
        return '<p class="muted">Sin datos en el periodo.</p>'
    body = []
    for r in rows:
        body.append(
            f"<tr><td>{_esc(r.get('etiqueta'))}</td>"
            f"<td class='r'>{_num(r.get('entradas'))}</td>"
            f"<td class='r'>{_num(r.get('salidas'))}</td></tr>"
        )
    hdr = "<tr><th>Periodo</th><th>Entradas</th><th>Salidas</th></tr>"
    return f"<table class='grid'>{hdr}{''.join(body)}</table>"


def _serie_tabla(series: list[dict[str, Any]] | None, value_fmt: Any = _cop) -> str:
    if not series:
        return '<p class="muted">Sin datos en el periodo.</p>'
    rows = []
    for s in series:
        rows.append(
            f"<tr><td>{_esc(s.get('etiqueta'))}</td>"
            f"<td class='r'>{value_fmt(s.get('valor'))}</td></tr>"
        )
    return f"<table class='grid'><tbody>{''.join(rows)}</tbody></table>"


def _tabla_mensual(reporte: dict[str, Any]) -> str:
    rows = reporte.get("tablaMensual") or []
    if not rows:
        return ""
    hdr = (
        "<tr><th>Periodo</th><th>Ventas</th><th>Nº</th><th>Ticket</th>"
        "<th>Gastos</th><th>Entregas</th><th>Transf.</th><th>Ahorros</th><th>Margen</th><th>Ratio</th></tr>"
    )
    body = []
    for r in rows:
        body.append(
            "<tr>"
            f"<td>{_esc(r.get('bucket'))}</td>"
            f"<td class='r'>{_cop(r.get('ventas'))}</td>"
            f"<td class='r'>{_num(r.get('numero'))}</td>"
            f"<td class='r'>{_cop(r.get('ticket'))}</td>"
            f"<td class='r'>{_cop(r.get('gastos')) if r.get('gastos') is not None else '—'}</td>"
            f"<td class='r'>{_cop(r.get('entregas')) if r.get('entregas') is not None else '—'}</td>"
            f"<td class='r'>{_cop(r.get('transferencias')) if r.get('transferencias') is not None else '—'}</td>"
            f"<td class='r'>{_cop(r.get('ahorros')) if r.get('ahorros') is not None else '—'}</td>"
            f"<td class='r'>{'—' if r.get('margen') is None else _pct_cell(r.get('margen'))}</td>"
            f"<td class='r'>{'—' if r.get('ratioGastos') is None else _pct_cell(r.get('ratioGastos'))}</td>"
            "</tr>"
        )
    total_row = reporte.get("tablaMensualTotal")
    if not total_row:
        kpis = reporte.get("kpis") or {}

        def _sum_key(key: str) -> float:
            acc = 0.0
            for r in rows:
                v = r.get(key)
                if v is not None:
                    try:
                        acc += float(v)
                    except (TypeError, ValueError):
                        pass
            return acc

        nsum = sum(int(r.get("numero") or 0) for r in rows)
        ventas_t = _sum_key("ventas")
        total_row = {
            "bucket": "TOTAL",
            "ventas": ventas_t,
            "numero": nsum,
            "ticket": (ventas_t / nsum) if nsum else kpis.get("ticketPromedio"),
            "gastos": _sum_key("gastos"),
            "entregas": _sum_key("entregas"),
            "transferencias": _sum_key("transferencias"),
            "ahorros": _sum_key("ahorros"),
            "margen": kpis.get("margen"),
            "ratioGastos": kpis.get("ratioGastos"),
        }
    t = total_row
    body.append(
        "<tr style='font-weight:bold;background:#f3e8f4;'>"
        f"<td>{_esc(t.get('bucket', 'TOTAL'))}</td>"
        f"<td class='r'>{_cop(t.get('ventas'))}</td>"
        f"<td class='r'>{_num(t.get('numero'))}</td>"
        f"<td class='r'>{_cop(t.get('ticket'))}</td>"
        f"<td class='r'>{_cop(t.get('gastos')) if t.get('gastos') is not None else '—'}</td>"
        f"<td class='r'>{_cop(t.get('entregas')) if t.get('entregas') is not None else '—'}</td>"
        f"<td class='r'>{_cop(t.get('transferencias')) if t.get('transferencias') is not None else '—'}</td>"
        f"<td class='r'>{_cop(t.get('ahorros')) if t.get('ahorros') is not None else '—'}</td>"
        f"<td class='r'>{'—' if t.get('margen') is None else _pct_cell(t.get('margen'))}</td>"
        f"<td class='r'>{'—' if t.get('ratioGastos') is None else _pct_cell(t.get('ratioGastos'))}</td>"
        "</tr>"
    )
    return f"<table class='grid'>{hdr}{''.join(body)}</table>"


def _secciones_tipos_excluidos(
    tipos_excl: list[dict[str, Any]], art: dict[str, Any], pc: Any
) -> str:
    secciones = tipos_excl or []
    if not secciones and (art.get("valor") or art.get("unidades")):
        secciones = [
            {
                "titulo": "PRODUCTOS ARTISTICOS",
                "valor": art.get("valor"),
                "unidades": art.get("unidades"),
                "facturas": art.get("facturas"),
                "porMes": art.get("porMes"),
                "top": art.get("top"),
            }
        ]
    out: list[str] = []
    for sec in secciones:
        titulo = _esc(sec.get("titulo") or f"PRODUCTOS {sec.get('referencia', '')}")
        out.append(f"<h2>{titulo}</h2>")
        out.append(
            pc.stat_grid(
                [
                    ("Valor vendido", _cop(sec.get("valor"))),
                    ("Unidades", _num(sec.get("unidades"))),
                    ("Facturas", _num(sec.get("facturas"))),
                ]
            )
        )
        por_mes = sec.get("porMes") or []
        lab_pm = [str(x.get("etiqueta") or "") for x in por_mes]
        val_pm = []
        for x in por_mes:
            try:
                val_pm.append(float(x.get("valor", 0)))
            except (TypeError, ValueError):
                val_pm.append(0.0)
        out.append("<h3 style='font-size:10pt;color:#4A154B;'>Valor por mes</h3>")
        out.append(pc.css_vbars(lab_pm, [("Valor", pc.C_MAGENTA, val_pm)]))
        out.append("<h3 style='font-size:10pt;color:#4A154B;'>Mas vendidos</h3>")
        out.append(pc.css_hbars(pc._kv(sec.get("top")), pc.C_CYAN, limit=10))
    return "".join(out)


def _html_document(reporte: dict[str, Any]) -> str:
    meta = reporte.get("meta") or {}
    filtros = meta.get("filtros") or {}
    kpis = reporte.get("kpis") or {}
    graf = reporte.get("graficos") or {}
    dev = reporte.get("devoluciones") or {}
    art = reporte.get("artisticos") or {}
    tipos_excl = reporte.get("tipos_excluidos_venta") or []
    inv = reporte.get("inventario") or {}
    sitio = reporte.get("sitio") or {}
    desde = _esc(filtros.get("desde", ""))
    hasta = _esc(filtros.get("hasta", ""))
    leyenda = _esc(meta.get("leyenda", ""))
    gen = _esc(meta.get("generatedAt", ""))
    monthly = meta.get("modo") == "mensual"

    kpi_cards = [
        ("Total de ventas", _kpi_money(kpis.get("ventasNetas"))),
        ("Ticket promedio", _kpi_money(kpis.get("ticketPromedio"))),
        ("Promedio mensual", _kpi_money(kpis.get("promedioMensual"))),
        ("Total de gastos", _kpi_money(kpis.get("gastos"))),
        ("Total de entregas", _kpi_money(kpis.get("entregas"))),
        ("Total de transferencias", _kpi_money(kpis.get("transferencias"))),
        ("Total de ahorros", _kpi_money(kpis.get("ahorros"))),
        ("Margen de ganancia", _pct_cell(kpis.get("margen"))),
        ("Ratio de gastos", _pct_cell(kpis.get("ratioGastos"))),
    ]
    chunks = []
    for i in range(0, len(kpi_cards), 3):
        row = kpi_cards[i : i + 3]
        inner = "".join(
            f'<div class="kpi"><p class="l">{_esc(lbl)}</p><p class="v">{v}</p></div>'
            for lbl, v in row
        )
        chunks.append(f'<div class="kpis">{inner}</div>')
    kpi_html = "".join(chunks)

    sitio_txt = _esc(sitio.get("mensaje") or "")
    if sitio.get("estado") not in ("bloqueado", "no_disponible"):
        sitio_txt = (
            f"Visitas: {_num(sitio.get('visitas'))} · "
            f"WhatsApp carrito: {_num(sitio.get('clicsWhatsappCarrito'))} · "
            f"WhatsApp promos: {_num(sitio.get('clicsWhatsappPromociones'))}"
        )

    from apps.m09_analitica import pdf_charts as pc

    v_lab, v_vals = pc.serie_from_periodo(graf.get("ventasPorPeriodo"))
    g_lab, g_vals = pc.serie_from_periodo(graf.get("gastosPorPeriodo"))
    labels = v_lab or g_lab
    chart_ventas = pc.svg_vbars(
        labels,
        [("Ventas", pc.C_MAGENTA, v_vals if v_vals else [0.0] * len(labels))],
    )
    chart_gastos = pc.svg_vbars(
        labels,
        [("Gastos", pc.C_PLUM, g_vals if g_vals else [0.0] * len(labels))],
    )
    chart_cambio = pc.svg_change_bars(graf.get("cambioPct") or [])
    chart_donut = pc.svg_donut(pc._kv(graf.get("gastosPorCategoria")))
    chart_uni = pc.svg_hbars(pc._kv(graf.get("unidadesPorCategoria")), pc.C_CYAN)
    chart_top = pc.svg_hbars(pc._kv(graf.get("topProductos")), pc.C_MAGENTA)
    chart_bottom = pc.svg_hbars(pc._kv(graf.get("bottomProductos")), pc.C_SUN)
    inv_ent = inv.get("entradasSalidas") or []
    ent_lab = [str(x.get("etiqueta") or "") for x in inv_ent]
    ent_e = [float(x.get("entradas") or 0) for x in inv_ent]
    ent_s = [float(x.get("salidas") or 0) for x in inv_ent]
    chart_inv = pc.svg_vbars(
        ent_lab,
        [
            ("Entradas", pc.C_CYAN, ent_e),
            ("Salidas", pc.C_MAGENTA, ent_s),
        ],
    )
    chart_bajo = pc.svg_hbars(pc._kv(inv.get("bajoMinimoTop")), pc.C_MAGENTA)
    chart_rot = pc.svg_hbars(pc._kv(inv.get("rotacionTop")), pc.C_PLUM)
    sitio_mes = sitio.get("visitasPorMes") or []
    s_lab, s_vals = pc.serie_from_periodo(sitio_mes)
    chart_visitas = pc.css_vbars(s_lab, [("Visitas", pc.C_CYAN, s_vals)])
    chart_promo = pc.css_hbars(pc._kv(sitio.get("promoClics")), pc.C_MAGENTA)
    dev_top = pc.css_hbars(pc._kv(dev.get("topProductos")), pc.C_PLUM)
    sitio_stats = pc.stat_grid(
        [
            ("Visitas", _num(sitio.get("visitas"))),
            ("WhatsApp carrito", _num(sitio.get("clicsWhatsappCarrito"))),
            ("WhatsApp promos", _num(sitio.get("clicsWhatsappPromociones"))),
        ]
    )
    inv_stats = pc.stat_grid(
        [
            ("Unidades en stock", _num(inv.get("unidadesEnStock"))),
            ("Referencias bajo mínimo", _num(len(inv.get("bajoMinimoTop") or []))),
            ("Rotación máx.", _num((inv.get("rotacionTop") or [{}])[0].get("valor") if inv.get("rotacionTop") else None)),
        ]
    )
    d_lab, d_vals = pc.serie_from_periodo(dev.get("porMes"))
    chart_dev_mes = pc.svg_vbars(d_lab, [("Devuelto", pc.C_MAGENTA, d_vals)])

    mini_blocks = ""
    for mini in graf.get("miniCategorias") or []:
        if not isinstance(mini, dict):
            continue
        tit = _esc(mini.get("categoria") or "")
        items = mini.get("items") or []
        mini_blocks += (
            f'<div class="mini"><h4>{tit}</h4>{pc.svg_hbars(pc._kv(items), pc.C_CYAN, limit=6)}</div>'
        )

    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"/>
<title>Reporte analítica · Mundo Pinturas Diana</title>
<style>
@page {{ size: A4; margin: 1.4cm; }}
body {{ font-family: Helvetica, Arial, sans-serif; color: #1b1220; font-size: 9pt; }}
.cover {{ background: #4A154B; color: #fff; padding: 28px 24px; margin: -1.4cm -1.4cm 20px -1.4cm; }}
.cover h1 {{ margin: 8px 0; font-size: 26pt; }}
.cover .sub {{ color: #e9d3ea; font-size: 11pt; }}
.bar {{ height: 6px; background: #E11D74; margin: 0 -1.4cm 16px -1.4cm; }}
h2 {{ color: #4A154B; font-size: 14pt; border-left: 4px solid #E11D74; padding-left: 10px; margin-top: 22px; }}
.blurb {{ color: #5b4a5e; margin: 6px 0 12px; }}
.kpis {{ width: 100%; margin-bottom: 8px; }}
.kpi {{ display: inline-block; width: 31%; border: 1px solid #e6d6e7; border-radius: 8px; padding: 10px; margin: 0 1% 8px 0; vertical-align: top; box-sizing: border-box; }}
.cols2 {{ width: 100%; }}
.col {{ display: inline-block; width: 48%; vertical-align: top; }}
.kpi .l {{ font-size: 7pt; text-transform: uppercase; color: #7a6a7d; margin: 0; }}
.kpi .v {{ font-size: 13pt; font-weight: bold; color: #4A154B; margin: 4px 0 0; }}
table.grid {{ width: 100%; border-collapse: collapse; margin: 8px 0; font-size: 8pt; }}
table.grid th {{ background: #4A154B; color: #fff; padding: 6px; text-align: right; }}
table.grid th:first-child {{ text-align: left; }}
table.grid td {{ border-bottom: 1px solid #eadbea; padding: 5px; }}
table.grid td.r {{ text-align: right; font-family: monospace; }}
table.bars td {{ padding: 3px 0; border-bottom: 1px dotted #e6d6e7; }}
table.bars td.r {{ text-align: right; font-weight: bold; }}
.muted {{ color: #888; font-style: italic; }}
.footer {{ margin-top: 24px; font-size: 7pt; color: #7a6a7d; border-top: 1px solid #eadbea; padding-top: 8px; }}
.page {{ page-break-before: always; padding-top: 8px; }}
.hrow {{ display: flex; justify-content: space-between; font-size: 8pt; margin-top: 6px; }}
.htrack {{ height: 6px; background: #f3e8f4; border-radius: 4px; margin-bottom: 4px; }}
.hf {{ height: 6px; border-radius: 4px; }}
.donut-wrap {{ display: table; width: 100%; }}
.donut-wrap svg {{ display: inline-block; vertical-align: middle; }}
.donut-legend {{ list-style: none; padding: 0; margin: 0; font-size: 8pt; display: inline-block; vertical-align: middle; }}
.donut-legend .sw {{ display: inline-block; width: 8px; height: 8px; margin-right: 4px; }}
.mini {{ margin: 10px 0; padding: 8px; border: 1px solid #eadbea; border-radius: 6px; }}
.mini h4 {{ margin: 0 0 6px; color: #4A154B; font-size: 9pt; }}
.stat-grid {{ width: 100%; margin: 8px 0; }}
.stat {{ display: inline-block; width: 31%; border: 1px solid #e6d6e7; border-radius: 8px; padding: 8px; margin: 0 1% 8px 0; box-sizing: border-box; vertical-align: top; }}
.stat .sl {{ margin: 0; font-size: 7pt; text-transform: uppercase; color: #7a6a7d; }}
.stat .sv {{ margin: 4px 0 0; font-size: 11pt; font-weight: bold; color: #4A154B; }}
.vchart .vl {{ font-size: 8pt; width: 72px; vertical-align: top; }}
.vbar-row {{ margin-bottom: 4px; }}
.vtrack {{ display: inline-block; width: 55%; height: 6px; background: #f3e8f4; border-radius: 4px; vertical-align: middle; }}
.vfill {{ height: 6px; border-radius: 4px; }}
.vn {{ font-size: 7pt; color: #7a6a7d; margin-right: 4px; }}
.vv {{ font-size: 7pt; font-weight: bold; margin-left: 4px; }}
</style></head><body>
<div class="cover">
  <p style="color:#ffc93c;font-weight:bold;margin:0;">MUNDO PINTURAS DIANA</p>
  <h1>Reporte de analítica</h1>
  <p class="sub">{desde} – {hasta} · {'Desglose mensual' if monthly else 'Periodo único'}</p>
  <p style="font-size:8pt;color:#cfa9d1;margin:8px 0 0;">Generado: {gen}</p>
</div>
<div class="bar"></div>
<p class="blurb">{leyenda}</p>

<h2>Indicadores del periodo</h2>
<p class="blurb">Ventas de productos normales; artísticos en sección aparte.</p>
<div class="kpis">{kpi_html}</div>

<h2>{'Desglose por mes' if monthly else 'Periodo seleccionado'}</h2>
{_tabla_mensual(reporte)}

<div class="page"><h2>Ventas y gastos</h2>
<p class="blurb">Evolución y distribución de gastos (gráficos como en el panel).</p>
<div class="cols2">
  <div class="col"><h3 style="font-size:10pt;color:#4A154B;">Ventas por periodo</h3>{chart_ventas}</div>
  <div class="col"><h3 style="font-size:10pt;color:#4A154B;">Gastos por periodo</h3>{chart_gastos}</div>
</div>
<h3 style="font-size:10pt;color:#4A154B;">Cambio porcentual mes a mes</h3>
{chart_cambio}
<h3 style="font-size:10pt;color:#4A154B;">Gastos por categoría</h3>
{chart_donut}
</div>

<div class="page"><h2>Productos</h2>
<p class="blurb">Unidades vendidas de productos normales.</p>
<h3 style="font-size:10pt;color:#4A154B;">Unidades por categoría</h3>
{chart_uni}
<div class="cols2">
  <div class="col"><h3 style="font-size:10pt;color:#4A154B;">Más vendidos</h3>{chart_top}</div>
  <div class="col"><h3 style="font-size:10pt;color:#4A154B;">Menos vendidos</h3>{chart_bottom}</div>
</div>
{mini_blocks}
</div>

<div class="page"><h2>Sitio web</h2>
<p class="blurb">{sitio_txt}</p>
{sitio_stats}
<h3 style="font-size:10pt;color:#4A154B;">Visitas por periodo</h3>
{chart_visitas}
<h3 style="font-size:10pt;color:#4A154B;">Clics WhatsApp por promoción</h3>
{chart_promo}
</div>

<div class="page"><h2>Inventario</h2>
<p class="blurb">Movimientos de stock en el periodo seleccionado.</p>
{inv_stats}
<h3 style="font-size:10pt;color:#4A154B;">Entradas vs salidas</h3>
{chart_inv}
<div class="cols2">
  <div class="col"><h3 style="font-size:10pt;color:#4A154B;">Bajo mínimo</h3>{chart_bajo}</div>
  <div class="col"><h3 style="font-size:10pt;color:#4A154B;">Mayor rotación</h3>{chart_rot}</div>
</div>
</div>

<div class="page"><h2>Devoluciones</h2>
<p class="blurb">{_num(dev.get('conteo'))} devoluciones · {_cop(dev.get('valor'))} devuelto.</p>
<h3 style="font-size:10pt;color:#4A154B;">Valor devuelto por periodo</h3>
{chart_dev_mes}
<h3 style="font-size:10pt;color:#4A154B;">Más devueltos</h3>
{dev_top}
{_secciones_tipos_excluidos(tipos_excl, art, pc)}
</div>

<p class="footer">Mundo Pinturas Diana · Montos en COP · Reporte generado desde MPDW</p>
</body></html>"""


def _pdf_latin(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1")


def _minimal_pdf_fallback(title: str, text: str) -> bytes:
    raw = _pdf_latin(title + "\n" + text[:8000])
    safe = raw.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = safe.splitlines()[:48]
    content = ["BT /F1 10 Tf 50 750 Td"]
    for i, line in enumerate(lines):
        content.append(f"({line[:96]}) Tj")
        if i + 1 < len(lines):
            content.append("0 -14 Td")
    content.append("ET")
    stream = "\n".join(content)
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources<< /Font<< /F1 5 0 R >> >> >>endobj\n"
        b"4 0 obj<< /Length "
        + str(len(stream.encode("latin-1", "replace"))).encode()
        + b" >>stream\n"
        + stream.encode("latin-1", "replace")
        + b"\nendstream endobj\n"
        b"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n"
        b"xref\n0 6\n0000000000 65535 f \n"
        b"trailer<< /Size 6 /Root 1 0 R >>\nstartxref\n0\n%%EOF"
    )


def render_pdf_html(reporte: dict[str, Any]) -> bytes:
    html_doc = _html_document(reporte)
    try:
        from xhtml2pdf import pisa

        out = io.BytesIO()
        err = pisa.CreatePDF(html_doc, dest=out, encoding="utf-8")
        if err.err:
            raise RuntimeError(f"xhtml2pdf error count={err.err}")
        data = out.getvalue()
        if data[:4] == b"%PDF":
            return data
    except Exception as exc:
        logger.warning("xhtml2pdf fallo: %s", exc)
    meta = reporte.get("meta") or {}
    filtros = meta.get("filtros") or {}
    titulo = f"Analitica {filtros.get('desde', '')} - {filtros.get('hasta', '')}"
    return _minimal_pdf_fallback(titulo, html_doc)
