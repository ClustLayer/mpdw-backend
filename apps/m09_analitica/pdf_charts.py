"""Gráficos SVG para PDF analítica (paridad con panel/charts.tsx)."""

from __future__ import annotations

import html
import math
from typing import Any

C_PLUM = "#4A154B"
C_MAGENTA = "#E11D74"
C_CYAN = "#00ACC1"
C_SUN = "#ffc93c"
C_INK = "#1b1220"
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


def svg_vbars(
    labels: list[str],
    series: list[tuple[str, str, list[float]]],
    *,
    width: int = 520,
    height: int = 180,
) -> str:
    if not labels or not series:
        return '<p class="muted">Sin datos.</p>'
    vals = [v for _, _, arr in series for v in arr]
    if not any(v > 0 for v in vals):
        return '<p class="muted">Sin datos.</p>'
    max_v = max(1.0, max(vals))
    w, h, L, R, T, B = width, height, 44, 6, 18, 24
    pw, ph = w - L - R, h - T - B
    gw = pw / max(1, len(labels))
    nser = len(series)
    bw = min(28.0, (gw * 0.7) / max(1, nser))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'width="100%" style="max-width:{width}px;height:auto;">'
    ]
    for t in (0, 0.5, 1):
        y = T + ph * (1 - t)
        parts.append(
            f'<line x1="{L}" x2="{w - R}" y1="{y:.1f}" y2="{y:.1f}" '
            f'stroke="{C_PLUM}" stroke-opacity="{0.35 if t == 0 else 0.12}"/>'
        )
        parts.append(
            f'<text x="{L - 4}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-size="8" fill="{C_INK}" fill-opacity="0.6">{_esc(_compact(max_v * t))}</text>'
        )
    for i, lab in enumerate(labels):
        cx = L + gw * i + gw / 2
        for j, (_, color, values) in enumerate(series):
            v = values[i] if i < len(values) else 0.0
            bar_h = (v / max_v) * ph if v > 0 else 0
            x = cx - (bw * nser) / 2 + bw * j
            y = T + ph - bar_h
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(bw - 2, 1):.1f}" '
                f'height="{max(bar_h, 1 if v > 0 else 0):.1f}" rx="2" fill="{color}"/>'
            )
        parts.append(
            f'<text x="{cx:.1f}" y="{h - 6}" text-anchor="middle" font-size="8" '
            f'fill="{C_INK}" fill-opacity="0.75">{_esc(lab)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def svg_hbars(items: list[tuple[str, float]], color: str = C_CYAN, limit: int = 10) -> str:
    rows = items[:limit]
    if not rows:
        return '<p class="muted">Sin datos.</p>'
    max_v = max(1.0, max(v for _, v in rows))
    parts = ['<div class="hbars">']
    for k, v in rows:
        pct = max(2.0, (v / max_v) * 100)
        parts.append(
            f'<div class="hrow"><span class="hl">{_esc(k[:48])}</span>'
            f'<span class="hv">{int(round(v)):,}</span></div>'
            f'<div class="htrack"><div class="hf" style="width:{pct:.1f}%;background:{color};"></div></div>'
        )
    parts.append("</div>")
    return "".join(parts)


def svg_donut(items: list[tuple[str, float]]) -> str:
    if not items or sum(v for _, v in items) <= 0:
        return '<p class="muted">No hay gastos en el periodo.</p>'
    shown = items[:7]
    if len(items) > 7:
        extra = sum(v for _, v in items[7:])
        shown = shown + [("Otras", extra)]
    total = sum(v for _, v in shown)
    R, r, cx, cy = 70, 42, 90, 90
    angle = -math.pi / 2
    paths: list[str] = []

    def pt(rad: float, a: float) -> tuple[float, float]:
        return cx + rad * math.cos(a), cy + rad * math.sin(a)

    for idx, (_, val) in enumerate(shown):
        a0 = angle
        span = (val / total) * math.pi * 2
        if len(shown) == 1:
            span -= 0.0001
        a1 = a0 + span
        large = 1 if a1 - a0 > math.pi else 0
        x0, y0 = pt(R, a0)
        x1, y1 = pt(R, a1)
        x2, y2 = pt(r, a1)
        x3, y3 = pt(r, a0)
        d = (
            f"M{x0:.2f} {y0:.2f} A{R} {R} 0 {large} 1 {x1:.2f} {y1:.2f} "
            f"L{x2:.2f} {y2:.2f} A{r} {r} 0 {large} 0 {x3:.2f} {y3:.2f} Z"
        )
        paths.append(f'<path d="{d}" fill="{PIE_COLORS[idx % len(PIE_COLORS)]}"/>')
        angle = a1
    legend = "".join(
        f'<li><span class="sw" style="background:{PIE_COLORS[i % len(PIE_COLORS)]};"></span>'
        f'{_esc(k)} <b>{(v / total * 100):.1f}%</b></li>'
        for i, (k, v) in enumerate(shown)
    )
    return (
        f'<div class="donut-wrap"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" '
        f'width="140" height="140">{"".join(paths)}'
        f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="10" font-weight="bold" fill="{C_PLUM}">'
        f'{_esc(_compact(total))}</text></svg><ul class="donut-legend">{legend}</ul></div>'
    )


def svg_change_bars(rows: list[dict[str, Any]]) -> str:
    if len(rows) < 2:
        return '<p class="muted">Se necesitan al menos dos periodos.</p>'
    parsed: list[tuple[str, float | None, float | None]] = []
    for r in rows:
        parsed.append(
            (
                str(r.get("etiqueta") or r.get("label") or ""),
                float(r["ventas"]) if r.get("ventas") is not None else None,
                float(r["gastos"]) if r.get("gastos") is not None else None,
            )
        )
    nums = [v for _, a, b in parsed for v in (a, b) if v is not None]
    if not nums:
        return '<p class="muted">Sin datos de cambio.</p>'
    lim = max(10.0, max(abs(x) for x in nums))
    w, h, L, R, T, B = 520, 200, 44, 6, 18, 24
    ph = h - T - B
    zero = T + ph / 2
    gw = (w - L - R) / len(parsed)
    bw = min(20.0, gw * 0.35)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" style="max-width:520px;">'
    ]
    for t in (-1, 0, 1):
        y = zero - t * (ph / 2)
        parts.append(
            f'<line x1="{L}" x2="{w - R}" y1="{y:.1f}" y2="{y:.1f}" stroke="{C_PLUM}" '
            f'stroke-opacity="{0.5 if t == 0 else 0.12}"/>'
        )
    for i, (lab, ventas, gastos) in enumerate(parsed):
        cx = L + gw * i + gw / 2
        for v, dx, color in ((ventas, -bw, C_MAGENTA), (gastos, 0, C_PLUM)):
            if v is None:
                continue
            hh = abs(v / lim) * (ph / 2)
            y = zero - hh if v >= 0 else zero
            parts.append(
                f'<rect x="{cx + dx:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(hh, 1):.1f}" '
                f'rx="1" fill="{color}"/>'
            )
        parts.append(
            f'<text x="{cx:.1f}" y="{h - 6}" text-anchor="middle" font-size="8">{_esc(lab)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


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
