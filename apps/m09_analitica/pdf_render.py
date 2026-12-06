"""PDF del reporte (WeasyPrint si está disponible)."""

from __future__ import annotations

from typing import Any


def render_pdf_html(reporte: dict[str, Any]) -> bytes:
    meta = reporte.get("meta") or {}
    filtros = meta.get("filtros") or {}
    html = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"/>
<title>Reporte analítica</title>
<style>
body {{ font-family: Helvetica, Arial, sans-serif; color: #1b1220; margin: 2rem; }}
h1 {{ color: #4A154B; }}
.note {{ font-size: 12px; color: #555; }}
</style></head><body>
<h1>Reporte de analítica · Mundo Pinturas Diana</h1>
<p>{filtros.get('desde', '')} – {filtros.get('hasta', '')}</p>
<p class="note">{meta.get('leyenda', '')}</p>
<p>Ventas netas (indicador): {(reporte.get('kpis') or {}).get('ventasNetas')}</p>
</body></html>"""
    try:
        from weasyprint import HTML  # type: ignore[import-untyped]

        return HTML(string=html).write_pdf()
    except Exception:
        return html.encode("utf-8")