"""Épica 11 — caja, jornada, movimientos y cuadre (HU 60–79)."""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, TypeVar

from django.db import transaction
from django.db.models import Model, Q, Sum
from django.utils import timezone

from apps.m02_sedes.models import Sedes
from apps.m05_clientes.mensajes import MSG_CONCURRENCIA
from apps.m06_ventas.repositories import SalesReadAdapter
from apps.m08_caja import mensajes as msg
from apps.m08_caja.admin_caja_service import AdminCajaService, _enmascarar_numero
from apps.m08_caja.dominio import VarianteCalculoEfectivo, calcular_efectivo_esperado
from apps.m08_caja.models import (
    TIPOS_CATEGORIA_MOV,
    Adiciones_base,
    Ahorros,
    Categorias_movimiento,
    Conceptos_movimiento,
    Cuentas_bancarias,
    Entregas_dinero,
    Gastos_caja,
    Reportes_diarios,
    Transferencias_caja,
)
from apps.m10_auditoria.services import AuditService
from contratos.dtos import AuditoriaDTO, AuthContext
from contratos.excepciones import ReglaNegocioError

TIPOS_VALIDOS_CAT = frozenset(TIPOS_CATEGORIA_MOV)
_TIPO_ALIAS = {
    "gasto": "Gasto",
    "transferencia": "Transferencia",
    "ahorro": "Ahorro",
    "Gasto": "Gasto",
    "Transferencia": "Transferencia",
    "Ahorro": "Ahorro",
}


def _norm_tipo_categoria(tipo: str) -> str:
    bruto = (tipo or "").strip()
    return _TIPO_ALIAS.get(bruto) or _TIPO_ALIAS.get(bruto.lower()) or ""


_Model = TypeVar("_Model", bound=Model)


def enmascarar_numero(numero: str) -> str:
    return _enmascarar_numero(numero)


def _dec(val: Any, *, positivo: bool = True) -> Decimal:
    try:
        d = Decimal(str(val))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION") from exc
    if positivo and d <= 0:
        raise ReglaNegocioError(msg.MSG_VALOR_POSITIVO, codigo="VALIDACION")
    return d


def _assert_sede(ctx: AuthContext, id_sede: int) -> Sedes:
    sede = Sedes.objects.filter(pk=id_sede, estado=True).first()
    if not sede:
        raise ReglaNegocioError(msg.MSG_SEDE, codigo="VALIDACION")
    if not ctx.es_global and id_sede not in ctx.sedes_asignadas:
        raise ReglaNegocioError(msg.MSG_SEDE, codigo="NO_AUTORIZADO")
    return sede


def _auditar(
    ctx: AuthContext, accion: str, entidad: str, entidad_id: int, motivo: str, audit: AuditService
) -> None:
    audit.registrar(
        AuditoriaDTO(
            id_usuario=ctx.id_usuario,
            accion=accion,
            entidad=entidad,
            id_entidad=entidad_id,
            motivo=motivo,
            id_correlacion=ctx.id_correlacion,
            ip=ctx.ip,
            user_agent=ctx.user_agent,
        )
    )


def _flt_decimal(val: Decimal | int | None) -> float:
    return float(val or 0)


def _as_decimal(val: Decimal | int | float | str | None) -> Decimal:
    if val is None:
        return Decimal("0")
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))


def _serializar_historial(r: Reportes_diarios) -> dict[str, Any]:
    return {
        "id_reporte_diario": r.id_reporte_diario,
        "fecha": r.fecha.isoformat(),
        "sede": r.id_sede.nombre if r.id_sede_id else "",
        "base_inicial": _flt_decimal(r.base_inicial),
        "entrega": _flt_decimal(r.total_entregas),
        "efectivo_esperado": _flt_decimal(r.efectivo_esperado),
        "efectivo_declarado": _flt_decimal(r.efectivo_declarado),
        "diferencia": _flt_decimal(r.diferencia),
        "estado": r.estado,
    }


def _serializar_reporte(r: Reportes_diarios) -> dict[str, Any]:
    return {
        "id_reporte_diario": r.id_reporte_diario,
        "id_sede": r.id_sede_id,
        "fecha": r.fecha.isoformat(),
        "estado": r.estado,
        "base_inicial": str(r.base_inicial),
        "base_adicional": str(r.base_adicional or 0),
        "venta_registrada": str(r.venta_registrada) if r.venta_registrada is not None else None,
        "total_ventas": str(r.total_ventas),
        "total_gastos": str(r.total_gastos),
        "total_ahorros": str(r.total_ahorros),
        "total_transferencias": str(r.total_transferencias),
        "total_entregas": str(r.total_entregas),
        "efectivo_esperado": str(r.efectivo_esperado) if r.efectivo_esperado is not None else None,
        "efectivo_declarado": str(r.efectivo_declarado)
        if r.efectivo_declarado is not None
        else None,
        "diferencia": str(r.diferencia) if r.diferencia is not None else None,
        "observaciones": r.observaciones,
        "version_fila": r.version_fila,
    }


class CajaEpic11Service:
    def __init__(self, audit: AuditService | None = None) -> None:
        self._audit = audit or AuditService()
        self._ventas = SalesReadAdapter()

    def _sumas_jornada(self, r: Reportes_diarios) -> dict[str, Decimal]:
        """Totales siempre desde tablas de movimientos de caja (HU 60–79)."""
        rid = r.id_reporte_diario
        gastos = self._sum(Gastos_caja, rid)
        ahorros = self._sum(Ahorros, rid)
        entregas = self._sum(Entregas_dinero, rid)
        adiciones = (
            Adiciones_base.objects.filter(id_reporte_diario_id=rid, anulado=False).aggregate(s=Sum("valor"))[
                "s"
            ]
            or Decimal("0")
        )
        transf_manual = (
            Transferencias_caja.objects.filter(
                id_reporte_diario_id=rid, anulado=False, origen="MANUAL"
            ).aggregate(s=Sum("valor"))["s"]
            or Decimal("0")
        )
        return {
            "gastos": gastos,
            "ahorros": ahorros,
            "entregas": entregas,
            "adiciones": adiciones,
            "transferencias": transf_manual,
        }

    def _nota_entrega(self, r: Reportes_diarios) -> str:
        ent = (
            Entregas_dinero.objects.filter(id_reporte_diario_id=r.id_reporte_diario, anulado=False)
            .order_by("-fecha_hora")
            .first()
        )
        if ent and getattr(ent, "descripcion", None):
            return str(ent.descripcion)
        return ""

    def cuadre_desde_reporte(self, r: Reportes_diarios) -> dict[str, Any]:
        r = Reportes_diarios.objects.select_related("id_sede").get(pk=r.pk)
        resumen = self._ventas.resumen_pagos_jornada(r.id_sede_id, r.fecha)
        ventas_pos = _as_decimal(resumen["efectivo"])
        ventas_cuadre = (
            _as_decimal(r.venta_registrada) if r.venta_registrada is not None else ventas_pos
        )
        movs = self._sumas_jornada(r)
        esperado = calcular_efectivo_esperado(
            r.base_inicial,
            movs["adiciones"],
            ventas_cuadre,
            movs["transferencias"],
            movs["gastos"],
            movs["ahorros"],
            movs["entregas"],
            variante=VarianteCalculoEfectivo.VARIANTE_B,
        )
        return {
            "fecha": r.fecha.isoformat(),
            "id_sede": r.id_sede_id,
            "sede": r.id_sede.nombre if r.id_sede_id else "",
            "estado_jornada": r.estado,
            "cerrado": r.estado == "CERRADO",
            "base_inicial": _flt_decimal(r.base_inicial),
            "ventas_efectivo": _flt_decimal(ventas_cuadre),
            "ventas_transferencia": _flt_decimal(resumen["transferencia"]),
            "ventas_tarjeta": _flt_decimal(resumen["tarjeta"]),
            "adiciones": _flt_decimal(movs["adiciones"]),
            "gastos": _flt_decimal(movs["gastos"]),
            "ahorros": _flt_decimal(movs["ahorros"]),
            "transferencias": _flt_decimal(movs["transferencias"]),
            "entrega": _flt_decimal(movs["entregas"]),
            "entrega_nota": self._nota_entrega(r),
            "efectivo_esperado": _flt_decimal(esperado),
            "ventas_registrada": r.venta_registrada is not None,
            "cantidad_ventas": int(resumen["cantidad"]),
            "version_fila": r.version_fila,
            "id_reporte_diario": r.id_reporte_diario,
        }

    def detalle_arqueo(self, ctx: AuthContext, id_reporte: int) -> dict[str, Any]:
        r = Reportes_diarios.objects.select_related("id_sede").filter(pk=id_reporte).first()
        if not r:
            raise ReglaNegocioError(msg.MSG_NO_ENCONTRADO, codigo="NO_ENCONTRADO")
        _assert_sede(ctx, r.id_sede_id)
        r = self._recalcular_totales(r)
        cuadre = self.cuadre_desde_reporte(r)
        return {
            "id_reporte_diario": r.id_reporte_diario,
            "cuadre": cuadre,
            **cuadre,
            "efectivo_declarado": _flt_decimal(r.efectivo_declarado),
            "diferencia": _flt_decimal(r.diferencia),
            "observaciones": (r.observaciones_cierre or r.observaciones or "").strip(),
        }

    # —— Catálogos ——
    def listar_categorias(self, tipo: str | None, q: str) -> dict[str, Any]:
        qs = Categorias_movimiento.objects.all().order_by("nombre")
        if tipo:
            tip = _norm_tipo_categoria(tipo)
            if tip:
                qs = qs.filter(tipo_movimiento=tip)
        texto = (q or "").strip()
        if texto:
            qs = qs.filter(Q(nombre__icontains=texto) | Q(descripcion__icontains=texto))
        items = [
            {
                "id_categoria_movimiento": c.id_categoria_movimiento,
                "nombre": c.nombre,
                "tipo_movimiento": c.tipo_movimiento,
                "descripcion": c.descripcion,
                "estado": c.estado,
                "version_fila": c.version_fila,
            }
            for c in qs
        ]
        return {
            "items": items,
            "total": len(items),
            "mensaje": msg.MSG_CAT_LISTADO.format(n=len(items)),
        }

    @transaction.atomic
    def crear_categoria(self, ctx: AuthContext, datos: dict[str, Any]) -> dict[str, Any]:
        nombre = (datos.get("nombre") or "").strip()
        tipo = _norm_tipo_categoria(str(datos.get("tipo_movimiento") or ""))
        if not nombre or tipo not in TIPOS_VALIDOS_CAT:
            raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
        c = Categorias_movimiento.objects.create(
            nombre=nombre[:100],
            tipo_movimiento=tipo,
            descripcion=str(datos.get("descripcion") or "")[:2000],
            estado=bool(datos.get("estado", True)),
        )
        _auditar(
            ctx,
            "CREAR_CATEGORIA_CAJA",
            "Categorias_movimiento",
            c.id_categoria_movimiento,
            nombre,
            self._audit,
        )
        item = {
            "id_categoria_movimiento": c.id_categoria_movimiento,
            "nombre": c.nombre,
            "tipo_movimiento": c.tipo_movimiento,
            "descripcion": c.descripcion,
            "estado": c.estado,
            "version_fila": c.version_fila,
        }
        return {"mensaje": msg.MSG_CAT_CREADA, "item": item}

    @transaction.atomic
    def actualizar_categoria(
        self, ctx: AuthContext, pk: int, datos: dict[str, Any]
    ) -> dict[str, Any]:
        c = Categorias_movimiento.objects.select_for_update().filter(pk=pk).first()
        if not c:
            raise ReglaNegocioError(msg.MSG_NO_ENCONTRADO, codigo="NO_ENCONTRADO")
        if int(datos.get("version_fila") or 0) != c.version_fila:
            raise ReglaNegocioError(MSG_CONCURRENCIA, codigo="CONCURRENCIA")
        nombre = (datos.get("nombre") or c.nombre).strip()
        tipo = _norm_tipo_categoria(str(datos.get("tipo_movimiento") or c.tipo_movimiento))
        if not nombre or tipo not in TIPOS_VALIDOS_CAT:
            raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
        c.nombre = nombre[:100]
        c.tipo_movimiento = tipo
        c.descripcion = str(datos.get("descripcion") or c.descripcion)[:2000]
        if "estado" in datos:
            c.estado = bool(datos.get("estado"))
        c.version_fila += 1
        c.save()
        _auditar(
            ctx,
            "EDITAR_CATEGORIA_CAJA",
            "Categorias_movimiento",
            c.id_categoria_movimiento,
            nombre,
            self._audit,
        )
        item = next(
            x
            for x in self.listar_categorias(None, nombre)["items"]
            if x["id_categoria_movimiento"] == pk
        )
        return {"mensaje": msg.MSG_CAT_ACTUALIZADA, "item": item}

    def listar_conceptos(self, tipo: str | None, q: str) -> dict[str, Any]:
        qs = Conceptos_movimiento.objects.select_related("id_categoria").order_by("nombre")
        if tipo:
            tip = _norm_tipo_categoria(tipo) or tipo
            qs = qs.filter(id_categoria__tipo_movimiento=tip)
        texto = (q or "").strip()
        if texto:
            qs = qs.filter(Q(nombre__icontains=texto) | Q(descripcion__icontains=texto))
        items = [
            {
                "id_concepto_movimiento": c.id_concepto_movimiento,
                "nombre": c.nombre,
                "id_categoria": c.id_categoria_id,
                "id_categoria_movimiento": c.id_categoria_id,
                "categoria_nombre": c.id_categoria.nombre,
                "tipo_movimiento": c.id_categoria.tipo_movimiento.lower(),
                "valor_sugerido": str(c.valor_sugerido) if c.valor_sugerido is not None else None,
                "descripcion": c.descripcion,
                "detalle_sugerido": c.descripcion,
                "estado": c.estado,
                "version_fila": c.version_fila,
            }
            for c in qs
        ]
        return {"items": items, "mensaje": msg.MSG_CON_LISTADO.format(n=len(items))}

    @transaction.atomic
    def crear_concepto(self, ctx: AuthContext, datos: dict[str, Any]) -> dict[str, Any]:
        nombre = (datos.get("nombre") or "").strip()
        id_cat = int(datos.get("id_categoria") or datos.get("id_categoria_movimiento") or 0)
        cat = Categorias_movimiento.objects.filter(pk=id_cat, estado=True).first()
        if not nombre or not cat:
            raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
        sugerido = datos.get("valor_sugerido")
        vs = _dec(sugerido, positivo=False) if sugerido not in (None, "") else None
        detalle = str(datos.get("descripcion") or datos.get("detalle_sugerido") or "")[:2000]
        c = Conceptos_movimiento.objects.create(
            nombre=nombre[:255],
            id_categoria=cat,
            valor_sugerido=vs,
            descripcion=detalle,
            estado=bool(datos.get("estado", True)),
        )
        _auditar(
            ctx,
            "CREAR_CONCEPTO_CAJA",
            "Conceptos_movimiento",
            c.id_concepto_movimiento,
            nombre,
            self._audit,
        )
        item = {
            "id_concepto_movimiento": c.id_concepto_movimiento,
            "nombre": c.nombre,
            "id_categoria": c.id_categoria_id,
            "tipo_movimiento": cat.tipo_movimiento,
            "valor_sugerido": str(c.valor_sugerido) if c.valor_sugerido is not None else None,
            "descripcion": c.descripcion,
            "estado": c.estado,
            "version_fila": c.version_fila,
        }
        return {"mensaje": msg.MSG_CON_CREADO, "item": item}

    @transaction.atomic
    def actualizar_concepto(
        self, ctx: AuthContext, pk: int, datos: dict[str, Any]
    ) -> dict[str, Any]:
        c = (
            Conceptos_movimiento.objects.select_for_update()
            .select_related("id_categoria")
            .filter(pk=pk)
            .first()
        )
        if not c:
            raise ReglaNegocioError(msg.MSG_NO_ENCONTRADO, codigo="NO_ENCONTRADO")
        if int(datos.get("version_fila") or 0) != c.version_fila:
            raise ReglaNegocioError(MSG_CONCURRENCIA, codigo="CONCURRENCIA")
        nombre = (datos.get("nombre") or c.nombre).strip()
        if not nombre:
            raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
        id_cat_in = datos.get("id_categoria") or datos.get("id_categoria_movimiento")
        if id_cat_in:
            cat = Categorias_movimiento.objects.filter(pk=int(id_cat_in), estado=True).first()
            if not cat:
                raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
            c.id_categoria = cat
        if "valor_sugerido" in datos:
            raw = datos.get("valor_sugerido")
            c.valor_sugerido = _dec(raw, positivo=False) if raw not in (None, "") else None
        c.nombre = nombre[:255]
        if "descripcion" in datos or "detalle_sugerido" in datos:
            c.descripcion = str(datos.get("descripcion") or datos.get("detalle_sugerido") or "")[
                :2000
            ]
        if "estado" in datos:
            c.estado = bool(datos.get("estado"))
        c.version_fila += 1
        c.save()
        _auditar(
            ctx,
            "EDITAR_CONCEPTO_CAJA",
            "Conceptos_movimiento",
            c.id_concepto_movimiento,
            nombre,
            self._audit,
        )
        item = next(
            x for x in self.listar_conceptos(None, "")["items"] if x["id_concepto_movimiento"] == pk
        )
        return {"mensaje": msg.MSG_CON_ACTUALIZADO, "item": item}

    def listar_cuentas_enmascaradas(self, **kwargs: Any) -> dict[str, Any]:
        data = AdminCajaService().listar(**kwargs)
        for it in data.get("items", []):
            it["numero"] = enmascarar_numero(it.get("numero") or "")
        return data

    # —— Jornada ——
    def _cerrar_jornada_automatica(self, ctx: AuthContext, r: Reportes_diarios) -> None:
        r = self._recalcular_totales(r)
        esperado = r.efectivo_esperado or Decimal("0")
        r.efectivo_declarado = esperado
        r.diferencia = Decimal("0")
        r.base_siguiente = esperado
        r.observaciones_cierre = "Cierre automático — jornada vencida."
        r.estado = "CERRADO"
        r.fecha_cierre = timezone.now()
        r.id_usuario_cierre_id = ctx.id_usuario
        r.version_fila += 1
        r.save()
        _auditar(
            ctx,
            "CIERRE_AUTOMATICO_JORNADA",
            "Reportes_diarios",
            r.id_reporte_diario,
            msg.MSG_CIERRE_AUTO,
            self._audit,
        )

    def _abrir_jornada_interna(self, ctx: AuthContext, id_sede: int, dia: date) -> Reportes_diarios:
        ultimo = (
            Reportes_diarios.objects.filter(id_sede_id=id_sede, estado="CERRADO")
            .order_by("-fecha")
            .first()
        )
        base = Decimal("0")
        if ultimo:
            if ultimo.base_siguiente is not None:
                base = ultimo.base_siguiente
            elif ultimo.efectivo_declarado is not None:
                base = ultimo.efectivo_declarado
        r = Reportes_diarios.objects.create(
            id_sede_id=id_sede,
            fecha=dia,
            base_inicial=base,
            estado="ABIERTO",
            id_usuario_apertura_id=ctx.id_usuario,
        )
        _auditar(
            ctx,
            "APERTURA_JORNADA",
            "Reportes_diarios",
            r.id_reporte_diario,
            f"Sede {id_sede}",
            self._audit,
        )
        return r

    @transaction.atomic
    def _sincronizar_jornada_hoy(self, ctx: AuthContext, id_sede: int) -> None:
        hoy = timezone.localdate()
        vencidas = list(
            Reportes_diarios.objects.select_for_update().filter(
                id_sede_id=id_sede, estado="ABIERTO", fecha__lt=hoy
            )
        )
        for r in vencidas:
            self._cerrar_jornada_automatica(ctx, r)
        if Reportes_diarios.objects.filter(id_sede_id=id_sede, fecha=hoy).exists():
            return
        if Reportes_diarios.objects.filter(id_sede_id=id_sede, estado="ABIERTO").exists():
            return
        self._abrir_jornada_interna(ctx, id_sede, hoy)

    def _reporte_del_dia(self, ctx: AuthContext, id_sede: int) -> Reportes_diarios | None:
        _assert_sede(ctx, id_sede)
        self._sincronizar_jornada_hoy(ctx, id_sede)
        hoy = timezone.localdate()
        abierto = Reportes_diarios.objects.filter(
            id_sede_id=id_sede, estado="ABIERTO", fecha=hoy
        ).first()
        if abierto:
            return abierto
        return Reportes_diarios.objects.filter(id_sede_id=id_sede, fecha=hoy).first()

    def _reporte_abierto(self, ctx: AuthContext, id_sede: int) -> Reportes_diarios:
        r = self._reporte_del_dia(ctx, id_sede)
        if not r or r.estado != "ABIERTO":
            raise ReglaNegocioError(
                msg.MSG_JORNADA_CERRADA if r else msg.MSG_JORNADA_AUSENTE,
                codigo="JORNADA_CERRADA",
            )
        return r

    @transaction.atomic
    def apertura_jornada(
        self, ctx: AuthContext, id_sede: int, fecha: date | None = None
    ) -> dict[str, Any]:
        _assert_sede(ctx, id_sede)
        dia = fecha or timezone.localdate()
        if Reportes_diarios.objects.filter(id_sede_id=id_sede, estado="ABIERTO").exists():
            raise ReglaNegocioError(msg.MSG_JORNADA_YA_ABIERTA, codigo="VALIDACION")
        if Reportes_diarios.objects.filter(id_sede_id=id_sede, fecha=dia).exists():
            raise ReglaNegocioError(msg.MSG_JORNADA_FECHA, codigo="VALIDACION")
        r = self._abrir_jornada_interna(ctx, id_sede, dia)
        return {"mensaje": msg.MSG_JORNADA_ABIERTA, "reporte": _serializar_reporte(r)}

    @transaction.atomic
    def base_inicial_primera(self, ctx: AuthContext, id_sede: int, monto: Any) -> dict[str, Any]:
        _assert_sede(ctx, id_sede)
        if Reportes_diarios.objects.filter(id_sede_id=id_sede).exists():
            raise ReglaNegocioError(msg.MSG_BASE_NO_PRIMERA, codigo="VALIDACION")
        valor = _dec(monto)
        r = Reportes_diarios.objects.create(
            id_sede_id=id_sede,
            fecha=timezone.localdate(),
            base_inicial=valor,
            estado="ABIERTO",
            id_usuario_apertura_id=ctx.id_usuario,
        )
        return {"mensaje": msg.MSG_BASE_INICIAL, "reporte": _serializar_reporte(r)}

    def jornada_actual(self, ctx: AuthContext, id_sede: int) -> dict[str, Any]:
        r = self._reporte_del_dia(ctx, id_sede)
        if not r:
            return {"reporte": None, "mensaje": msg.MSG_JORNADA_AUSENTE}
        self._recalcular_totales(r)
        return {"reporte": _serializar_reporte(r), "mensaje": msg.MSG_JORNADA_ACTUAL}

    def _sum(self, model: type[_Model], reporte_id: int, campo: str = "valor") -> Decimal:
        agg = model.objects.filter(id_reporte_diario_id=reporte_id, anulado=False).aggregate(  # type: ignore[attr-defined]
            s=Sum(campo)
        )
        return agg["s"] or Decimal("0")

    @transaction.atomic
    def _recalcular_totales(self, r: Reportes_diarios) -> Reportes_diarios:
        r = Reportes_diarios.objects.select_for_update().get(pk=r.pk)
        movs = self._sumas_jornada(r)
        r.total_gastos = movs["gastos"]
        r.total_ahorros = movs["ahorros"]
        r.total_entregas = movs["entregas"]
        r.base_adicional = movs["adiciones"]
        r.total_transferencias = Transferencias_caja.objects.filter(
            id_reporte_diario_id=r.id_reporte_diario, anulado=False
        ).aggregate(s=Sum("valor"))["s"] or Decimal("0")
        ventas_pos = self._ventas.total_ventas_efectivo_jornada(r.id_sede_id, r.fecha)
        r.total_ventas = ventas_pos
        ventas_cuadre = r.venta_registrada if r.venta_registrada is not None else ventas_pos
        r.efectivo_esperado = calcular_efectivo_esperado(
            r.base_inicial,
            movs["adiciones"],
            ventas_cuadre,
            movs["transferencias"],
            movs["gastos"],
            movs["ahorros"],
            movs["entregas"],
            variante=VarianteCalculoEfectivo.VARIANTE_B,
        )
        r.save(
            update_fields=[
                "total_gastos",
                "total_ahorros",
                "total_transferencias",
                "total_entregas",
                "base_adicional",
                "total_ventas",
                "efectivo_esperado",
            ]
        )
        return r

    def cuadre_tiempo_real(self, ctx: AuthContext, id_sede: int) -> dict[str, Any]:
        r = self._reporte_del_dia(ctx, id_sede)
        if not r:
            raise ReglaNegocioError(msg.MSG_JORNADA_AUSENTE, codigo="JORNADA_CERRADA")
        r = self._recalcular_totales(r)
        return self.cuadre_desde_reporte(r)

    def _categoria_tipo(self, id_categoria: int, tipo: str) -> Categorias_movimiento:
        c = Categorias_movimiento.objects.filter(
            pk=id_categoria, estado=True, tipo_movimiento=tipo
        ).first()
        if not c:
            raise ReglaNegocioError(msg.MSG_CATEGORIA_TIPO, codigo="VALIDACION")
        return c

    def _preparar_datos_movimiento(self, datos: dict[str, Any]) -> dict[str, Any]:
        out = dict(datos)
        id_con = out.get("id_concepto") or out.get("id_concepto_movimiento")
        if id_con and not out.get("id_concepto"):
            out["id_concepto"] = id_con
        if out.get("detalle") and not out.get("descripcion"):
            out["descripcion"] = out["detalle"]
        if out.get("tipo_movimiento") and not out.get("tipo"):
            out["tipo"] = str(out["tipo_movimiento"]).strip().lower()
        tipo_raw = str(out.get("tipo") or out.get("tipo_movimiento") or "").strip().lower()
        if id_con and tipo_raw in {"gasto", "ahorro", "transferencia"} and not out.get("id_categoria"):
            concepto = (
                Conceptos_movimiento.objects.select_related("id_categoria")
                .filter(pk=int(id_con), estado=True)
                .first()
            )
            if not concepto:
                raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
            out["id_categoria"] = concepto.id_categoria_id
            cat_tipo = concepto.id_categoria.tipo_movimiento
            esperado = _norm_tipo_categoria(str(out.get("tipo") or out.get("tipo_movimiento") or ""))
            if esperado and cat_tipo != esperado:
                raise ReglaNegocioError(msg.MSG_CATEGORIA_TIPO, codigo="VALIDACION")
            if not out.get("tipo"):
                out["tipo"] = cat_tipo.lower()
        return out

    @transaction.atomic
    def registrar_movimiento(self, ctx: AuthContext, datos: dict[str, Any]) -> dict[str, Any]:
        d = self._preparar_datos_movimiento(datos)
        tipo = str(d.get("tipo_movimiento") or d.get("tipo") or "gasto").strip().lower()
        if tipo in {"gasto", "ahorro"}:
            return self.registrar_gasto_o_ahorro(ctx, d)
        if tipo == "transferencia":
            if not d.get("referencia"):
                d["referencia"] = timezone.now().strftime("CAJA-%Y%m%d%H%M%S")
            if not d.get("id_cuenta_bancaria"):
                cuenta = Cuentas_bancarias.objects.filter(estado=True).order_by("pk").first()
                if not cuenta:
                    raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
                d["id_cuenta_bancaria"] = cuenta.id_cuenta_bancaria
            return self.registrar_transferencia(ctx, d)
        if tipo == "adicion":
            d.pop("id_concepto", None)
            d.pop("id_categoria", None)
            d["motivo"] = str(d.get("motivo") or d.get("descripcion") or "Adición de base")[:255]
            return self.registrar_adicion(ctx, d)
        raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")

    @transaction.atomic
    def registrar_gasto_o_ahorro(self, ctx: AuthContext, datos: dict[str, Any]) -> dict[str, Any]:
        datos = self._preparar_datos_movimiento(datos)
        id_sede = int(datos.get("id_sede") or 0)
        _assert_sede(ctx, id_sede)
        r = self._reporte_abierto(ctx, id_sede)
        tipo = (datos.get("tipo") or "gasto").strip().lower()
        if tipo not in {"gasto", "ahorro"}:
            raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
        if not datos.get("id_concepto"):
            raise ReglaNegocioError(msg.MSG_CONCEPTO_REQUERIDO, codigo="VALIDACION")
        cat_tipo = "Gasto" if tipo == "gasto" else "Ahorro"
        cat = self._categoria_tipo(int(datos.get("id_categoria") or 0), cat_tipo)
        valor = _dec(datos.get("valor"))
        desc = (datos.get("descripcion") or "").strip() or cat.nombre
        id_concepto = int(datos["id_concepto"]) if datos.get("id_concepto") else None
        modelo = Gastos_caja if tipo == "gasto" else Ahorros
        row = modelo.objects.create(
            id_reporte_diario=r,
            id_categoria=cat,
            id_concepto_id=id_concepto,
            valor=valor,
            descripcion=desc,
            id_usuario_id=ctx.id_usuario,
        )
        self._recalcular_totales(r)
        _auditar(ctx, f"REGISTRAR_{tipo.upper()}", modelo.__name__, row.pk, desc, self._audit)
        return {"mensaje": msg.MSG_MOV_REGISTRADO, "id": row.pk, "tipo": tipo}

    def listar_gastos_ahorros(
        self,
        ctx: AuthContext,
        id_sede: int,
        *,
        pestana: str = "gasto",
        page: int = 1,
        page_size: int = 15,
    ) -> dict[str, Any]:
        try:
            r = self._reporte_abierto(ctx, id_sede)
        except ReglaNegocioError:
            return {
                "gastos": [],
                "ahorros": [],
                "items": [],
                "total": 0,
                "mensaje": msg.MSG_JORNADA_AUSENTE,
            }

        def _serial_ga(row: Gastos_caja | Ahorros, tipo: str) -> dict[str, Any]:
            usuario = getattr(row.id_usuario, "email", "") if row.id_usuario_id else ""
            concepto_nombre = row.id_concepto.nombre if row.id_concepto_id and row.id_concepto else ""
            id_con = row.id_concepto_id
            return {
                "id": row.pk,
                "id_movimiento": row.pk,
                "tipo": tipo,
                "tipo_movimiento": tipo,
                "valor": str(row.valor),
                "descripcion": row.descripcion,
                "detalle": row.descripcion,
                "concepto": concepto_nombre,
                "id_concepto_movimiento": id_con,
                "anulado": row.anulado,
                "fecha_hora": row.fecha_hora.isoformat(),
                "usuario": usuario,
                "bloqueado": False,
                "editable": r.estado == "ABIERTO" and not row.anulado,
                "version_fila": row.version_fila,
            }

        def _serial_adicion(row: Adiciones_base) -> dict[str, Any]:
            usuario = getattr(row.id_usuario, "email", "") if row.id_usuario_id else ""
            return {
                "id": row.id_adicion,
                "id_movimiento": row.id_adicion,
                "tipo": "adicion",
                "tipo_movimiento": "adicion",
                "valor": str(row.valor),
                "descripcion": row.motivo,
                "detalle": row.motivo,
                "concepto": "Adición de base",
                "id_concepto_movimiento": None,
                "anulado": row.anulado,
                "fecha_hora": row.fecha_hora.isoformat(),
                "usuario": usuario,
                "bloqueado": True,
                "editable": False,
                "version_fila": 1,
            }

        def _serial_transf(row: Transferencias_caja) -> dict[str, Any]:
            locked = not row.editable or row.origen == "VENTA"
            return {
                "id": row.id_transferencia,
                "id_movimiento": row.id_transferencia,
                "tipo": "transferencia",
                "tipo_movimiento": "transferencia",
                "valor": str(row.valor),
                "descripcion": row.referencia,
                "detalle": row.observaciones or row.referencia,
                "concepto": "",
                "id_concepto_movimiento": None,
                "anulado": row.anulado,
                "fecha_hora": row.fecha_hora.isoformat(),
                "usuario": "",
                "bloqueado": locked,
                "editable": r.estado == "ABIERTO" and not locked and not row.anulado,
                "version_fila": row.version_fila,
            }

        gastos_rows = [
            _serial_ga(row, "gasto")
            for row in Gastos_caja.objects.filter(id_reporte_diario=r, anulado=False).select_related(
                "id_concepto", "id_usuario"
            )
        ]
        ahorros_rows = [
            _serial_ga(row, "ahorro")
            for row in Ahorros.objects.filter(id_reporte_diario=r, anulado=False).select_related(
                "id_concepto", "id_usuario"
            )
        ]
        all_rows: list[dict[str, Any]] = gastos_rows + ahorros_rows
        all_rows.extend(
            _serial_adicion(row)
            for row in Adiciones_base.objects.filter(id_reporte_diario=r, anulado=False).select_related(
                "id_usuario"
            )
        )
        all_rows.extend(
            _serial_transf(row)
            for row in Transferencias_caja.objects.filter(
                id_reporte_diario=r, anulado=False, origen="MANUAL"
            )
        )
        all_rows.sort(key=lambda x: x["fecha_hora"], reverse=True)
        p = (pestana or "todos").strip().lower()
        if p in {"gasto", "ahorro", "adicion", "transferencia"}:
            filtered = [x for x in all_rows if x["tipo_movimiento"] == p]
        else:
            filtered = all_rows
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        start = (page - 1) * page_size
        items = filtered[start : start + page_size]

        return {
            "gastos": gastos_rows,
            "ahorros": ahorros_rows,
            "items": items,
            "total": len(filtered),
            "mensaje": msg.MSG_MOV_LISTADO,
        }

    @transaction.atomic
    def registrar_transferencia(self, ctx: AuthContext, datos: dict[str, Any]) -> dict[str, Any]:
        datos = self._preparar_datos_movimiento(datos)
        id_sede = int(datos.get("id_sede") or 0)
        _assert_sede(ctx, id_sede)
        r = self._reporte_abierto(ctx, id_sede)
        if datos.get("id_concepto") and not datos.get("id_categoria"):
            datos = self._preparar_datos_movimiento(datos)
        cat = self._categoria_tipo(int(datos.get("id_categoria") or 0), "Transferencia")
        cuenta = AdminCajaService().cuenta_activa(int(datos.get("id_cuenta_bancaria") or 0))
        valor = _dec(datos.get("valor"))
        ref = (datos.get("referencia") or "").strip()
        if not ref:
            raise ReglaNegocioError(msg.MSG_REFERENCIA, codigo="VALIDACION")
        t = Transferencias_caja.objects.create(
            id_reporte_diario=r,
            id_categoria=cat,
            id_cuenta_bancaria=cuenta,
            valor=valor,
            referencia=ref[:100],
            observaciones=str(datos.get("observaciones") or "")[:255],
            origen="MANUAL",
            editable=True,
            id_usuario_id=ctx.id_usuario,
        )
        self._recalcular_totales(r)
        _auditar(
            ctx,
            "REGISTRAR_TRANSFERENCIA",
            "Transferencias_caja",
            t.id_transferencia,
            ref,
            self._audit,
        )
        return {"mensaje": msg.MSG_TRANSFERENCIA, "id_transferencia": t.id_transferencia}

    def listar_transferencias(self, ctx: AuthContext, id_sede: int) -> dict[str, Any]:
        _assert_sede(ctx, id_sede)
        r = Reportes_diarios.objects.filter(id_sede_id=id_sede, estado="ABIERTO").first()
        if not r:
            return {"items": [], "mensaje": msg.MSG_JORNADA_AUSENTE}
        items = [
            {
                "id_transferencia": t.id_transferencia,
                "valor": str(t.valor),
                "referencia": t.referencia,
                "origen": t.origen,
                "editable": t.editable,
                "anulado": t.anulado,
                "id_cuenta_bancaria": t.id_cuenta_bancaria_id,
            }
            for t in Transferencias_caja.objects.filter(id_reporte_diario=r).order_by("-fecha_hora")
        ]
        return {"items": items, "mensaje": msg.MSG_MOV_LISTADO}

    @transaction.atomic
    def registrar_adicion(self, ctx: AuthContext, datos: dict[str, Any]) -> dict[str, Any]:
        id_sede = int(datos.get("id_sede") or 0)
        _assert_sede(ctx, id_sede)
        r = self._reporte_abierto(ctx, id_sede)
        a = Adiciones_base.objects.create(
            id_reporte_diario=r,
            valor=_dec(datos.get("valor")),
            motivo=str(datos.get("motivo") or "Adición de base")[:255],
            id_usuario_id=ctx.id_usuario,
        )
        self._recalcular_totales(r)
        return {"mensaje": msg.MSG_ADICION, "id_adicion": a.id_adicion}

    @transaction.atomic
    def registrar_entrega(self, ctx: AuthContext, datos: dict[str, Any]) -> dict[str, Any]:
        id_sede = int(datos.get("id_sede") or 0)
        _assert_sede(ctx, id_sede)
        r = self._reporte_abierto(ctx, id_sede)
        valor = _dec(datos.get("valor"), positivo=False)
        if valor < 0:
            raise ReglaNegocioError(msg.MSG_ENTREGA_NEG, codigo="VALIDACION")
        e = Entregas_dinero.objects.create(
            id_reporte_diario=r,
            valor=valor,
            descripcion=str(datos.get("descripcion") or "")[:255],
            id_usuario_id=ctx.id_usuario,
        )
        self._recalcular_totales(r)
        return {"mensaje": msg.MSG_ENTREGA, "id_entrega": e.id_entrega}

    @transaction.atomic
    def corregir_movimiento(
        self, ctx: AuthContext, tipo: str, pk: int, datos: dict[str, Any]
    ) -> dict[str, Any]:
        tipo = tipo.strip().lower()
        row: Gastos_caja | Ahorros | Transferencias_caja | None
        if tipo == "gasto":
            row = Gastos_caja.objects.select_for_update().filter(pk=pk).first()
        elif tipo == "ahorro":
            row = Ahorros.objects.select_for_update().filter(pk=pk).first()
        elif tipo == "transferencia":
            row = Transferencias_caja.objects.select_for_update().filter(pk=pk).first()
            if row and not row.editable and row.origen == "VENTA":
                raise ReglaNegocioError(
                    msg.MSG_TRANSFERENCIA_FACTURADA, codigo="TRANSFERENCIA_FACTURADA"
                )
        else:
            raise ReglaNegocioError(msg.MSG_VALIDACION, codigo="VALIDACION")
        if not row:
            raise ReglaNegocioError(msg.MSG_NO_ENCONTRADO, codigo="NO_ENCONTRADO")
        rep = row.id_reporte_diario
        if rep.estado != "ABIERTO":
            raise ReglaNegocioError(msg.MSG_JORNADA_CERRADA, codigo="JORNADA_CERRADA")
        _assert_sede(ctx, rep.id_sede_id)
        if datos.get("eliminar"):
            datos["anulado"] = True
        vf = int(datos.get("version_fila") or 0)
        if vf and vf != row.version_fila:
            raise ReglaNegocioError(MSG_CONCURRENCIA, codigo="CONCURRENCIA")
        if datos.get("detalle") and not datos.get("descripcion"):
            datos["descripcion"] = datos["detalle"]
        id_con = datos.get("id_concepto") or datos.get("id_concepto_movimiento")
        if id_con and hasattr(row, "id_concepto_id"):
            row.id_concepto_id = int(id_con)
        if "valor" in datos and hasattr(row, "valor"):
            row.valor = _dec(datos["valor"])
        if "descripcion" in datos and hasattr(row, "descripcion"):
            row.descripcion = str(datos["descripcion"])[:2000]
        if "anulado" in datos:
            row.anulado = bool(datos.get("anulado"))
            row.motivo_anulacion = str(datos.get("motivo_anulacion") or "")[:255]
        row.version_fila += 1
        row.save()
        self._recalcular_totales(rep)
        return {"mensaje": msg.MSG_CORREGIDO}

    def registrar_adjunto_stub(self, ctx: AuthContext, datos: dict[str, Any]) -> dict[str, Any]:
        nombre = (datos.get("nombre_original") or "soporte.pdf")[:255]
        return {"mensaje": msg.MSG_ADJUNTO_STUB, "nombre_original": nombre, "pendiente": True}

    @transaction.atomic
    def actualizar_venta_registrada(
        self, ctx: AuthContext, id_sede: int, datos: dict[str, Any]
    ) -> dict[str, Any]:
        _assert_sede(ctx, id_sede)
        r = self._reporte_abierto(ctx, id_sede)
        if int(datos.get("version_fila") or 0) != r.version_fila:
            raise ReglaNegocioError(MSG_CONCURRENCIA, codigo="CONCURRENCIA")
        if "venta_registrada" in datos:
            raw = datos.get("venta_registrada")
            if isinstance(raw, bool):
                if raw:
                    r.venta_registrada = self._ventas.total_ventas_efectivo_jornada(
                        r.id_sede_id, r.fecha
                    )
                else:
                    r.venta_registrada = None
            elif raw not in (None, ""):
                r.venta_registrada = _dec(raw, positivo=False)
            else:
                r.venta_registrada = None
        self._recalcular_totales(r)
        return {"mensaje": msg.MSG_VENTA_REGISTRADA, "reporte": _serializar_reporte(r)}

    @transaction.atomic
    def cierre_jornada(
        self, ctx: AuthContext, id_sede: int, datos: dict[str, Any]
    ) -> dict[str, Any]:
        _assert_sede(ctx, id_sede)
        r = self._reporte_abierto(ctx, id_sede)
        vf = int(datos.get("version_fila") or 0)
        if vf and vf != r.version_fila:
            raise ReglaNegocioError(MSG_CONCURRENCIA, codigo="CONCURRENCIA")
        r = self._recalcular_totales(r)
        raw_decl = datos.get("efectivo_declarado")
        if raw_decl in (None, "") and datos.get("efectivo_contado") not in (None, ""):
            raw_decl = datos.get("efectivo_contado")
        declarado = _dec(raw_decl, positivo=False)
        r.efectivo_declarado = declarado
        r.diferencia = declarado - (r.efectivo_esperado or Decimal("0"))
        bs = datos.get("base_siguiente")
        if bs not in (None, ""):
            r.base_siguiente = _dec(bs, positivo=False)
        else:
            r.base_siguiente = declarado
        r.observaciones_cierre = str(
            datos.get("observaciones") or datos.get("observaciones_cierre") or ""
        )[:5000]
        r.estado = "CERRADO"
        r.fecha_cierre = timezone.now()
        r.id_usuario_cierre_id = ctx.id_usuario
        r.version_fila += 1
        r.save()
        _auditar(
            ctx, "CIERRE_JORNADA", "Reportes_diarios", r.id_reporte_diario, "Cierre", self._audit
        )
        return {"mensaje": msg.MSG_CIERRE, "reporte": _serializar_reporte(r)}

    @transaction.atomic
    def reapertura_jornada(
        self, ctx: AuthContext, id_sede: int, datos: dict[str, Any]
    ) -> dict[str, Any]:
        _assert_sede(ctx, id_sede)
        if Reportes_diarios.objects.filter(id_sede_id=id_sede, estado="ABIERTO").exists():
            raise ReglaNegocioError(msg.MSG_JORNADA_YA_ABIERTA, codigo="VALIDACION")
        id_reporte = int(datos.get("id_reporte_diario") or 0)
        r = (
            Reportes_diarios.objects.select_for_update()
            .filter(pk=id_reporte, id_sede_id=id_sede)
            .first()
        )
        if not r or r.estado != "CERRADO":
            raise ReglaNegocioError(msg.MSG_NO_ENCONTRADO, codigo="NO_ENCONTRADO")
        if int(datos.get("version_fila") or 0) != r.version_fila:
            raise ReglaNegocioError(MSG_CONCURRENCIA, codigo="CONCURRENCIA")
        r.estado = "ABIERTO"
        r.fecha_cierre = None
        r.id_usuario_cierre_id = None
        r.efectivo_declarado = None
        r.diferencia = None
        r.version_fila += 1
        r.save()
        _auditar(
            ctx,
            "REAPERTURA_JORNADA",
            "Reportes_diarios",
            r.id_reporte_diario,
            "Reapertura",
            self._audit,
        )
        return {"mensaje": msg.MSG_REAPERTURA, "reporte": _serializar_reporte(r)}

    def _qs_historial(
        self,
        ctx: AuthContext,
        id_sede: int | None,
        desde: str | None,
        hasta: str | None,
        estado: str | None,
    ):
        qs = Reportes_diarios.objects.select_related("id_sede").order_by("-fecha", "-id_reporte_diario")
        sede_id = int(id_sede or 0)
        if sede_id > 0:
            _assert_sede(ctx, sede_id)
            qs = qs.filter(id_sede_id=sede_id)
        elif not ctx.es_global:
            if not ctx.sedes_asignadas:
                raise ReglaNegocioError(msg.MSG_SEDE, codigo="NO_AUTORIZADO")
            qs = qs.filter(id_sede_id__in=ctx.sedes_asignadas)
        if desde:
            qs = qs.filter(fecha__gte=desde)
        if hasta:
            qs = qs.filter(fecha__lte=hasta)
        if estado:
            qs = qs.filter(estado=str(estado).upper())
        return qs

    def historial(
        self,
        ctx: AuthContext,
        id_sede: int | None,
        desde: str | None,
        hasta: str | None,
        *,
        estado: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        page = max(1, int(page or 1))
        page_size = min(100, max(1, int(page_size or 20)))
        qs = self._qs_historial(ctx, id_sede, desde, hasta, estado)
        total = qs.count()
        offset = (page - 1) * page_size
        items = [_serializar_historial(r) for r in qs[offset : offset + page_size]]
        return {
            "items": items,
            "total": total,
            "mensaje": msg.MSG_HISTORIAL.format(n=len(items)),
        }

    def exportar_historial(
        self,
        ctx: AuthContext,
        id_sede: int | None,
        formato: str,
        *,
        desde: str | None = None,
        hasta: str | None = None,
        estado: str | None = None,
    ) -> tuple[str, bytes, str]:
        data = self.historial(
            ctx, id_sede, desde, hasta, estado=estado, page=1, page_size=5000
        )
        if not data["items"]:
            raise ReglaNegocioError(msg.MSG_HISTORIAL_VACIO, codigo="EXPORT_VACIO")
        sede_suffix = int(id_sede or 0) if id_sede else "todas"
        nombre = f"caja-historial-sede-{sede_suffix}.csv"
        buff = io.StringIO()
        writer = csv.DictWriter(buff, fieldnames=list(data["items"][0].keys()))
        writer.writeheader()
        writer.writerows(data["items"])
        contenido = buff.getvalue().encode("utf-8-sig")
        mime = "text/csv"
        if (formato or "").lower() == "xlsx":
            try:
                from openpyxl import Workbook  # type: ignore[import-untyped]

                wb = Workbook()
                ws = wb.active
                ws.title = "historial"
                headers = list(data["items"][0].keys())
                ws.append(headers)
                for row in data["items"]:
                    ws.append([row.get(h) for h in headers])
                out = io.BytesIO()
                wb.save(out)
                contenido = out.getvalue()
                nombre = nombre.replace(".csv", ".xlsx")
                mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            except ImportError:
                pass
        return nombre, contenido, mime
