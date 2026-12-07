"""Parseo de filtros de analítica (America/Bogota)."""

from __future__ import annotations

import calendar
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.m09_analitica.constants import BOGOTA_TZ, CONTRACT_VERSION, MAX_RANGO_DIAS
from contratos.excepciones import ReglaNegocioError

_TZ = ZoneInfo(BOGOTA_TZ)
_DAY_RE_LEN = 10


@dataclass(frozen=True)
class FiltrosAnalitica:
    id_sede: int | None
    desde: date
    hasta: date
    mensual: bool

    def to_dict(self) -> dict[str, str | int | None]:
        return {
            "sede": self.id_sede,
            "desde": self.desde.isoformat(),
            "hasta": self.hasta.isoformat(),
            "mensual": self.mensual,
        }


def hoy_bogota() -> date:
    return timezone.now().astimezone(_TZ).date()


def _parse_day(raw: str | None) -> date | None:
    if not raw or len(raw) < _DAY_RE_LEN:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def default_rango() -> tuple[date, date]:
    hoy = hoy_bogota()
    hasta = hoy
    desde = hoy - timedelta(days=29)
    return desde, hasta


def parse_filtros(
    *,
    sede_raw: str | None,
    desde_raw: str | None,
    hasta_raw: str | None,
) -> FiltrosAnalitica:
    desde_p = _parse_day(desde_raw)
    hasta_p = _parse_day(hasta_raw)
    if not desde_p and not hasta_p:
        desde_p, hasta_p = default_rango()
    elif not desde_p and hasta_p:
        desde_p = hasta_p - timedelta(days=29)
    elif desde_p and not hasta_p:
        hasta_p = hoy_bogota()
    assert desde_p and hasta_p
    if hasta_p < desde_p:
        desde_p, hasta_p = hasta_p, desde_p
    if (hasta_p - desde_p).days + 1 > MAX_RANGO_DIAS:
        raise ReglaNegocioError(
            f"El rango no puede superar {MAX_RANGO_DIAS} días.",
            codigo="RANGO_INVALIDO",
        )
    id_sede: int | None = None
    if sede_raw and str(sede_raw).strip():
        try:
            id_sede = int(sede_raw)
        except ValueError as exc:
            raise ReglaNegocioError("Sede inválida.", codigo="SEDE_INVALIDA") from exc
    hy, hm = hasta_p.year, hasta_p.month
    ultimo = calendar.monthrange(hy, hm)[1]
    mensual = desde_p.day == 1 and hasta_p == date(hy, hm, ultimo)
    return FiltrosAnalitica(id_sede=id_sede, desde=desde_p, hasta=hasta_p, mensual=mensual)


def clave_cache(filtros: FiltrosAnalitica) -> str:
    blob = json.dumps(
        {"v": CONTRACT_VERSION, **filtros.to_dict()},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(blob.encode()).hexdigest()


def fin_dia_bogota(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=_TZ)


def inicio_dia_bogota(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=_TZ)
