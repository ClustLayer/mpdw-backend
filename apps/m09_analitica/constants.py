"""Constantes del módulo de analítica (épica 15)."""

from __future__ import annotations

CONTRACT_VERSION = "1.4.3-epic15"
MAX_RANGO_DIAS = 366
MAX_MESES_SERIE = 24
STATEMENT_TIMEOUT_MS = 120_000
MONGO_PIPELINE_TIMEOUT_MS = 2000
PROCESAR_CUOTA_DIARIA_DEFAULT = 3
BOGOTA_TZ = "America/Bogota"

PERM_MODULO = "analitica"
PERM_CONSULTAR = "Consultar"
PERM_EXPORTAR = "Exportar"

PERM_CLIENTES_MODULO = "analitica"
PERM_CLIENTES_ACCION = "Consultar"

EMPTY_SIN_PROCESAR_ESTADO = "sin_procesar"
