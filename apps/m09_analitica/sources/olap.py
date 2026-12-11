"""Fuente OLAP (ejecución 2) — desactivada por defecto."""

from __future__ import annotations

from typing import Any

from apps.m09_analitica.filtros import FiltrosAnalitica
from contratos.excepciones import ReglaNegocioError


class OlapAnalyticsSource:
    def build(self, filtros: FiltrosAnalitica, sedes: list[int] | None) -> dict[str, Any]:
        del filtros, sedes
        raise ReglaNegocioError(
            "La fuente OLAP aún no está disponible (ejecución 2).",
            codigo="OLAP_NO_DISPONIBLE",
        )
