"""Generación de buckets temporales."""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any

from apps.m09_analitica.filtros import FiltrosAnalitica

_MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def make_buckets(f: FiltrosAnalitica) -> list[dict[str, Any]]:
    if not f.mensual:
        return [
            {
                "clave": "all",
                "etiqueta": f"{f.desde.isoformat()} – {f.hasta.isoformat()}",
                "desde": f.desde.isoformat(),
                "hasta": f.hasta.isoformat(),
            }
        ]
    out: list[dict[str, Any]] = []
    y, m = f.desde.year, f.desde.month
    ey, em = f.hasta.year, f.hasta.month
    multi = y != ey
    while y < ey or (y == ey and m <= em):
        ult = calendar.monthrange(y, m)[1]
        cap = _MESES[m - 1].capitalize()
        label = f"{cap} {str(y)[2:]}" if multi else cap
        mm = f"{m:02d}"
        out.append(
            {
                "clave": f"{y}-{mm}",
                "etiqueta": label,
                "desde": f"{y}-{mm}-01",
                "hasta": f"{y}-{mm}-{ult:02d}",
            }
        )
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def bucket_key_for_day(d: date, f: FiltrosAnalitica) -> str:
    if not f.mensual:
        return "all"
    return f"{d.year}-{d.month:02d}"
