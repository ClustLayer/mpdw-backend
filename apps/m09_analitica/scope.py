"""Alcance por sede en analítica."""

from __future__ import annotations

from contratos.dtos import AuthContext
from contratos.excepciones import ReglaNegocioError


def validar_sede_filtro(ctx: AuthContext, id_sede: int | None) -> list[int] | None:
    """Retorna lista de sedes a filtrar en consultas, o None = todas permitidas."""
    if ctx.es_global:
        if id_sede is None:
            return None
        return [id_sede]
    permitidas = set(ctx.sedes_asignadas)
    if not permitidas:
        raise ReglaNegocioError("Sin sedes asignadas.", codigo="SEDE_PROHIBIDA")
    if id_sede is None:
        return list(permitidas)
    if id_sede not in permitidas:
        raise ReglaNegocioError("Sede fuera de su alcance.", codigo="SEDE_PROHIBIDA")
    return [id_sede]
