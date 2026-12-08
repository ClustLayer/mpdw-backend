"""Gráficos HTML/CSS para PDF analítica (compatibles con xhtml2pdf)."""

from __future__ import annotations

import html
from typing import Any

C_PLUM = "#4A154B"
C_MAGENTA = "#E11D74"
C_CYAN = "#00ACC1"
C_SUN = "#ffc93c"
PIE_COLORS = [C_MAGENTA, C_CYAN, C_PLUM, C_SUN, "#8a4b8c", "#5fc8d4", "#f27aac", "#b8935a"]


def _esc(s: Any) -> str:
    return html.escape("" if s is None else str(s))


def _kv(items: list[dict[str, Any]] | None) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    for it in items or []:
        k = str(it.get("etiqueta") or it.get("k") or "")
        v = it.get("valor", it.get("v", 0))
        try:
            out.append((k, float(v)))
        except (TypeError, ValueError):
            continue
    return out


def _compact(n: float) -> str:
    a = abs(n)
    s = "-" if n < 0 else ""
    if a >= 1e6:
        return f"{s}${a / 1e6:.1f}".replace(".", ",") + " M"
    if a >= 1e3:
        return f"{s}${int(round(a / 1e3))} mil"
    return f"{s}${int(round(a))}"


def stat_grid(pairs: list[tuple[str, str]]) -> str:
    if not pairs:
        return ""
    cells = "".join(
        f'<div class="stat"><p class="sl">{_esc(lbl)}</p><p class="sv">{_esc(val)}</p></div>'
        for lbl, val in pairs
    )
    return f'<div class="stat-grid">{cells}</div>'


def css_vbars(
    labels: list[str],
    series: list[tuple[str, str, list[float]]],
) -> str:
    if not labels or not series:
        return '<p class="muted">Sin datos.</p>'
    vals = [v for _, _, arr in series for v in arr]
    if not any(v > 0 for v in vals):
        return '<p class="muted">Sin datos.</p>'
    max_v = max(1.0, max(vals))
    parts = ['<table class="vchart" width="100%" cellpadding="2">']
    for i, lab in enumerate(labels):
        parts.append(f"<tr><td class='vl'>{_esc(lab)}</td><td>")
        for name, color, arr in series:
            v = arr[i] if i < len(arr) else 0.0
            pct = max(1.0, (v / max_v) * 100) if v > 0 else 0
            parts.append(
                f'<div class="vbar-row"><span class="vn">{_esc(name)}</span>'
                f'<div class="vtrack"><div class="vfill" style="width:{pct:.1f}%;background:{color};"></div></div>'
                f'<span class="vv">{_esc(_compact(v))}</span></div>'
            )
        parts.append("</td></tr>")
    parts.append("</table>")
    return "".join(parts)


def css_hbars(items: list[tuple[str, float]], color: str = C_CYAN, limit: int = 10) -> str:
    rows = items[:limit]
    if not rows:
        return '<p class="muted">Sin datos.</p>'
    max_v = max(1.0, max(v for _, v in rows))
    parts = ['<div class="hbars" style="margin-top:8px;">']
    for k, v in rows:
        pct = max(2.0, (v / max_v) * 100)
        parts.append(
            f'<div class="hrow"><span class="hl">{_esc(k[:52])}</span>'
            f'<span class="hv">{int(round(v)):,}</span></div>'
            f'<div class="htrack"><div class="hf" style="width:{pct:.1f}%;background:{color};"></div></div>'
        )
    parts.append("</div>")
    return "".join(parts)


def css_donut(items: list[tuple[str, float]]) -> str:
    if not items or sum(v for _, v in items) <= 0:
        return '<p class="muted">No hay gastos en el periodo.</p>'
    shown = items[:7]
    if len(items) > 7:
        shown = shown + [("Otras", sum(v for _, v in items[7:]))]
    total = sum(v for _, v in shown)
    parts = ['<table class="grid"><thead><tr><th>Categoría</th><th class="r">%</th><th class="r">Valor</th></tr></thead><tbody>']
    for i, (k, v) in enumerate(shown):
        pct = (v / total) * 100
        color = PIE_COLORS[i % len(PIE_COLORS)]
        parts.append(
            f"<tr><td><span class='sw' style='background:{color};'></span> {_esc(k)}</td>"
            f"<td class='r'>{pct:.1f}%</td><td class='r'>{_esc(_compact(v))}</td></tr>"
            f"<tr><td colspan='3'><div class='htrack'><div class='hf' style='width:{pct:.1f}%;background:{color};'></div></div></td></tr>"
        )
    parts.append(
        f"</tbody></table><p class='muted' style='margin-top:6px;'>Total gastos: <b>{_esc(_compact(total))}</b></p>"
    )
    return "".join(parts)


def css_change_table(rows: list[dict[str, Any]]) -> str:
    if len(rows) < 2:
        return '<p class="muted">Se necesitan al menos dos periodos para comparar.</p>'
    body = []
    for r in rows:
        lab = _esc(r.get("etiqueta") or r.get("label") or "")
        v = r.get("ventas")
        g = r.get("gastos")
        vs = f"{float(v):+.1f}%" if v is not None else "—"
        gs = f"{float(g):+.1f}%" if g is not None else "—"
        body.append(f"<tr><td>{lab}</td><td class='r'>{vs}</td><td class='r'>{gs}</td></tr>")
    return (
        "<table class='grid'><thead><tr><th>Periodo</th><th class='r'>Δ Ventas</th>"
        f"<th class='r'>Δ Gastos</th></tr></thead><tbody>{''.join(body)}</tbody></table>"
    )


# Alias históricos usados por pdf_render (sin SVG).
svg_vbars = css_vbars
svg_hbars = css_hbars
svg_donut = css_donut
svg_change_bars = css_change_table


def serie_from_periodo(items: list[dict[str, Any]] | None) -> tuple[list[str], list[float]]:
    labels: list[str] = []
    values: list[float] = []
    for it in items or []:
        labels.append(str(it.get("etiqueta") or it.get("bucket") or ""))
        try:
            values.append(float(it.get("valor", 0)))
        except (TypeError, ValueError):
            values.append(0.0)
    return labels, values
