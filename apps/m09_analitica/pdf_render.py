"""PDF del reporte (estilo demo) vía HTML + xhtml2pdf / WeasyPrint."""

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
    return f"{round(float(n)):,.0f}".replace(",", ".")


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
    return f"<table class='grid'>{hdr}{''.join(body)}</table>"


def _secciones_tipos_excluidos(tipos_excl: list[dict[str, Any]], art: dict[str, Any]) -> str:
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
            "<p class='blurb'>"
            f"Valor {_cop(sec.get('valor'))} · {_num(sec.get('unidades'))} unidades · "
            f"{_num(sec.get('facturas'))} facturas con { _esc(sec.get('referencia', 'tipo')) }."
            "</p>"
        )
        out.append(f"<h3 style='font-size:10pt;color:#4A154B;'>Mas vendidos</h3>{_rows_kv(sec.get('top'), 10)}")
        out.append(
            f"<h3 style='font-size:10pt;color:#4A154B;'>Unidades y valor por mes</h3>"
            f"{_serie_tabla(sec.get('porMes'))}"
        )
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

<h2>Ventas y gastos</h2>
<div class="cols2">
  <div class="col">
    <h3 style="font-size:10pt;color:#4A154B;">Ventas por periodo</h3>
    {_serie_tabla(graf.get("ventasPorPeriodo"))}
  </div>
  <div class="col">
    <h3 style="font-size:10pt;color:#4A154B;">Gastos por periodo</h3>
    {_serie_tabla(graf.get("gastosPorPeriodo"))}
  </div>
</div>
<h3 style="font-size:10pt;color:#4A154B;">Gastos por categoría</h3>
{_rows_kv(graf.get("gastosPorCategoria"), 12)}

<h2>Productos</h2>
<p class="blurb">Top unidades vendidas (sin identificar clientes).</p>
<h3 style="font-size:10pt;color:#4A154B;">Más vendidos</h3>
{_rows_kv(graf.get("topProductos"))}
<h3 style="font-size:10pt;color:#4A154B;">Por categoría</h3>
{_rows_kv(graf.get("unidadesPorCategoria"))}

<h2>Devoluciones</h2>
<p class="blurb">{_num(dev.get('conteo'))} devoluciones · {_cop(dev.get('valor'))} devuelto.</p>

{_secciones_tipos_excluidos(tipos_excl, art)}

<h2>Inventario</h2>
<p class="blurb">Stock {_num(inv.get('unidadesEnStock'))} u. · Bajo mínimo: {_num(inv.get('bajoMinimo'))}.</p>
<h3 style="font-size:10pt;color:#4A154B;">Entradas vs salidas</h3>
{_entradas_salidas_tabla(inv.get("entradasSalidas"))}

<h2>Sitio web</h2>
<p class="blurb">{sitio_txt}</p>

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
        from xhtml2pdf import pisa  # type: ignore[import-untyped]

        out = io.BytesIO()
        err = pisa.CreatePDF(html_doc, dest=out, encoding="utf-8")
        if err.err:
            raise RuntimeError(f"xhtml2pdf error count={err.err}")
        data = out.getvalue()
        if data[:4] == b"%PDF":
            return data
    except Exception as exc:
        logger.warning("xhtml2pdf fallo: %s", exc)
    try:
        from weasyprint import HTML  # type: ignore[import-untyped]

        data = HTML(string=html_doc).write_pdf()
        if data[:4] == b"%PDF":
            return data
    except Exception as exc:
        logger.warning("WeasyPrint fallo: %s", exc)
    meta = reporte.get("meta") or {}
    filtros = meta.get("filtros") or {}
    titulo = f"Analitica {filtros.get('desde', '')} - {filtros.get('hasta', '')}"
    return _minimal_pdf_fallback(titulo, html_doc)
