"""Fuente OLTP activa."""

from __future__ import annotations

from typing import Any

from apps.m09_analitica.filtros import FiltrosAnalitica
from apps.m09_analitica.oltp_builder import construir_reporte_oltp


class OltpAnalyticsSource:
    def build(self, filtros: FiltrosAnalitica, sedes: list[int] | None) -> dict[str, Any]:
        return construir_reporte_oltp(filtros, sedes)