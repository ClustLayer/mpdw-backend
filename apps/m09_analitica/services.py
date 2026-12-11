"""Casos de uso de analítica."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from apps.m05_clientes.models import Clientes
from apps.m09_analitica.cache_repo import (
    borrar_reporte,
    borrar_todos_reportes,
    guardar_reporte,
    leer_reporte,
)
from apps.m09_analitica.empty_payload import sin_procesar
from apps.m09_analitica.filtros import parse_filtros
from apps.m09_analitica.quota import consumir_cuota_procesar, usos_restantes_hoy
from apps.m09_analitica.scope import validar_sede_filtro
from apps.m09_analitica.sources.olap import OlapAnalyticsSource
from apps.m09_analitica.sources.oltp import OltpAnalyticsSource
from contratos.dtos import AuthContext
from contratos.excepciones import ReglaNegocioError

_PII_KEYS = re.compile(r"(nombre|apellido|documento|correo|telefono|email|usuario)", re.I)


class AnaliticaService:
    def __init__(self, repo: Any | None = None) -> None:
        self._repo_legacy = repo
        self._fuente = os.environ.get("ANALYTICS_SOURCE", "oltp").lower()

    def _source(self):
        if self._fuente == "olap":
            return OlapAnalyticsSource()
        return OltpAnalyticsSource()

    def estado(self) -> dict[str, Any]:
        from apps.m09_analitica.mongo_site import d02_aprobado

        return {
            "fuente": self._fuente,
            "d02Aprobado": d02_aprobado(),
            "usosRestantesHoy": usos_restantes_hoy(),
        }

    def obtener_reporte(
        self,
        ctx: AuthContext,
        *,
        sede_raw: str | None,
        desde_raw: str | None,
        hasta_raw: str | None,
    ) -> dict[str, Any]:
        filtros = parse_filtros(sede_raw=sede_raw, desde_raw=desde_raw, hasta_raw=hasta_raw)
        validar_sede_filtro(ctx, filtros.id_sede)
        cached = leer_reporte(filtros)
        if not cached:
            return sin_procesar(filtros)
        return _sanitizar_pii(cached)

    def procesar(
        self,
        ctx: AuthContext,
        *,
        sede_raw: str | None,
        desde_raw: str | None,
        hasta_raw: str | None,
    ) -> dict[str, Any]:
        filtros = parse_filtros(sede_raw=sede_raw, desde_raw=desde_raw, hasta_raw=hasta_raw)
        sedes = validar_sede_filtro(ctx, filtros.id_sede)
        ok, restantes, retry = consumir_cuota_procesar()
        if not ok:
            raise ReglaNegocioError(
                "Cuota diaria de procesamiento agotada. Intente después de medianoche (Bogotá).",
                codigo="CUOTA_PROCESAR",
                detalles=[{"retryAfter": retry}],
            )
        payload = self._source().build(filtros, sedes)
        payload = _sanitizar_pii(payload)
        guardar_reporte(
            filtros,
            payload,
            fuente=self._fuente,
            fecha_datos_hasta=filtros.hasta,
        )
        return {
            "generatedAt": payload["meta"]["generatedAt"],
            "fuente": self._fuente,
            "fechaDatosHasta": filtros.hasta.isoformat(),
            "usosRestantesHoy": restantes,
            "reporte": payload,
        }

    def segmentos_clientes(self, ctx: AuthContext) -> dict[str, Any]:
        del ctx
        total = Clientes.objects.filter(estado=True).count()
        con_doc = Clientes.objects.filter(estado=True).exclude(documento="").count()
        anon = max(0, total - con_doc)
        return {
            "activosMes": total,
            "nuevosMes": 0,
            "pctAnonimas": (anon / total * 100) if total else 0,
            "segmentos": [{"seudonimo": "C-0000", "etiqueta": "Agregado sin identificación nominal"}],
        }

    def top_clientes(self, ctx: AuthContext) -> dict[str, Any]:
        del ctx
        return {"items": [], "mensaje": "Sin listados nominales en esta ejecución."}

    def limpiar_cache(
        self,
        ctx: AuthContext,
        *,
        sede_raw: str | None,
        desde_raw: str | None,
        hasta_raw: str | None,
        todos: bool = False,
    ) -> dict[str, Any]:
        if todos:
            if not ctx.es_global:
                raise ReglaNegocioError("Solo administración global puede limpiar toda la caché.", codigo="SEDE_PROHIBIDA")
            n = borrar_todos_reportes()
            return {"mensaje": "Se eliminaron todos los reportes en caché.", "eliminados": n}
        filtros = parse_filtros(sede_raw=sede_raw, desde_raw=desde_raw, hasta_raw=hasta_raw)
        validar_sede_filtro(ctx, filtros.id_sede)
        borrar_reporte(filtros)
        return {"mensaje": "Caché del rango eliminada. Vuelva a procesar para regenerar.", "eliminados": 1}

    def obtener_ventas(self):
        """Retrocompatibilidad tests legacy — delega en repositorio BI."""
        if self._repo_legacy is not None:
            return self._repo_legacy.obtener_resumen_ventas_diarias()
        from apps.m09_analitica.repositories import AnaliticaRepository

        return AnaliticaRepository().obtener_resumen_ventas_diarias()


def _sanitizar_pii(data: dict[str, Any]) -> dict[str, Any]:
    try:
        text = json.dumps(data, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return data
    if _PII_KEYS.search(text):
        # Eliminar patrones obvios de contacto en cadenas (defensa en profundidad)
        text = re.sub(r'"[^"]*@[^"]+"', '"***"', text)
    return json.loads(text)
