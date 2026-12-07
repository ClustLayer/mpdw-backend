"""PDF de arqueo / cierre de jornada (estilo Mundo Pinturas)."""

from __future__ import annotations

import html
import io
from typing import Any


def _esc(s: Any) -> str:
    return html.escape("" if s is None else str(s))


def _cop(n: float | int | None) -> str:
    v = round(float(n or 0))
    return f"$ {v:,.0f}".replace(",", ".")


def _row(label: str, value: str, sign: str = "") -> str:
    return (
        f"<tr><td class='l'>{_esc(label)}</td>"
        f"<td class='r'>{_esc(sign)}{value}</td></tr>"
    )


def render_arqueo_pdf(detalle: dict[str, Any]) -> bytes:
    c = detalle.get("cuadre") or detalle
    fecha = _esc(c.get("fecha"))
    sede = _esc(c.get("sede"))
    estado = _esc(c.get("estado_jornada") or c.get("estado"))
    entrega = float(c.get("entrega") or 0)
    n_ventas = int(c.get("cantidad_ventas") or 0)
    esperado = float(c.get("efectivo_esperado") or 0)
    contado = detalle.get("efectivo_declarado")
    diff = detalle.get("diferencia")
    obs = _esc(detalle.get("observaciones") or c.get("observaciones") or "")

    rows = [
        _row("Base inicial", _cop(c.get("base_inicial"))),
        _row("Entrega (registro del día)", _cop(entrega)),
        _row(f"Ventas en efectivo ({n_ventas} ventas)", _cop(c.get("ventas_efectivo")), "+ "),
        _row("Adiciones de base", _cop(c.get("adiciones")), "+ "),
        _row("Gastos", _cop(c.get("gastos")), "− "),
        _row("Ahorros", _cop(c.get("ahorros")), "− "),
        _row("Transferencias (bloqueadas)", _cop(c.get("transferencias")), "− "),
        _row("Entrega", _cop(entrega), "− "),
    ]
    body_rows = "".join(rows)
    info = (
        f"Transferencia POS: {_cop(c.get('ventas_transferencia'))} · "
        f"Tarjeta: {_cop(c.get('ventas_tarjeta'))}"
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"/>
<title>Arqueo {fecha} · {sede}</title>
<style>
@page {{ size: A4; margin: 1.4cm; }}
body {{ font-family: Helvetica, Arial, sans-serif; color: #1b1220; font-size: 10pt; }}
.cover {{ background: #4A154B; color: #fff; padding: 24px; margin: -1.4cm -1.4cm 16px -1.4cm; }}
.bar {{ height: 5px; background: #E11D74; margin: 0 -1.4cm 12px -1.4cm; }}
h2 {{ color: #4A154B; font-size: 13pt; border-left: 4px solid #E11D74; padding-left: 8px; }}
table.grid {{ width: 100%; border-collapse: collapse; margin: 10px 0; }}
table.grid td {{ padding: 7px 4px; border-bottom: 1px solid #eadbea; }}
table.grid td.l {{ color: #5b4a5e; }}
table.grid td.r {{ text-align: right; font-weight: bold; color: #4A154B; }}
.total {{ font-size: 16pt; font-weight: bold; color: #4A154B; text-align: right; margin: 12px 0; }}
.muted {{ color: #7a6a7d; font-size: 8.5pt; }}
.box {{ border: 1px solid #e6d6e7; border-radius: 8px; padding: 12px; margin-top: 12px; }}
</style></head><body>
<div class="cover">
  <p style="color:#ffc93c;font-weight:bold;margin:0;">MUNDO PINTURAS DIANA</p>
  <h1 style="margin:6px 0 0;font-size:22pt;">Comprobante de arqueo</h1>
  <p style="margin:8px 0 0;">{fecha} · {sede} · {estado}</p>
</div>
<div class="bar"></div>
<h2>Cuadre de efectivo</h2>
<table class="grid"><tbody>{body_rows}</tbody></table>
<p class="total">Efectivo esperado: {_cop(esperado)}</p>
<p class="muted">{info}</p>
<div class="box">
  <p><b>Efectivo contado:</b> {_cop(contado if contado is not None else 0)}</p>
  <p><b>Diferencia:</b> {_cop(diff if diff is not None else 0)}</p>
  {"<p class='muted'>Observaciones: " + obs + "</p>" if obs else ""}
</div>
<p class="muted" style="margin-top:20px;">Documento generado desde MPDW · Montos en COP</p>
</body></html>"""

    try:
        from xhtml2pdf import pisa  # type: ignore[import-not-found]

        out = io.BytesIO()
        if not pisa.CreatePDF(html_doc, dest=out).err:
            data = out.getvalue()
            if data[:4] == b"%PDF":
                return data
    except Exception:
        pass
    return _minimal_pdf_fallback(f"Arqueo {fecha} - {sede}", html_doc)


def _minimal_pdf_fallback(title: str, text: str) -> bytes:
    """PDF mínimo válido si xhtml2pdf no está disponible."""
    safe = (title + "\n" + text[:2000]).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = safe.splitlines()[:40]
    content = ["BT /F1 10 Tf 50 750 Td"]
    for i, line in enumerate(lines):
        content.append(f"({line[:90]}) Tj")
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
        b"4 0 obj<< /Length " + str(len(stream)).encode() + b" >>stream\n" + stream.encode() + b"\nendstream endobj\n"
        b"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n"
        b"xref\n0 6\n0000000000 65535 f \n"
        b"trailer<< /Size 6 /Root 1 0 R >>\nstartxref\n0\n%%EOF"
    )
