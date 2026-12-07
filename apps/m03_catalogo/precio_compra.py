"""Último precio de compra desde kardex (entrada_compra), no desde Productos."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from django.db.models import DecimalField, OuterRef, Subquery
from django.db.models.functions import Coalesce

from apps.m04_inventario.models import Movimientos_inventario

_TIPO_ENTRADA = "entrada_compra"
_DECIMAL = DecimalField(max_digits=14, decimal_places=2)


def _subquery_ultimo() -> Subquery:
    mov = (
        Movimientos_inventario.objects.filter(
            id_inventario__id_producto_id=OuterRef("pk"),
            tipo_movimiento=_TIPO_ENTRADA,
        )
        .exclude(costo_unitario__isnull=True)
        .order_by("-fecha_hora", "-id_movimiento")
        .values("costo_unitario")[:1]
    )
    return Subquery(mov, output_field=_DECIMAL)


def anotar_ultimo_precio_compra(qs):
    return qs.annotate(
        ultimo_precio_compra=Coalesce(_subquery_ultimo(), Decimal("0"), output_field=_DECIMAL)
    )


def leer_ultimo_precio_compra(producto) -> Decimal:
    if hasattr(producto, "ultimo_precio_compra"):
        val = producto.ultimo_precio_compra
        return Decimal(val) if val is not None else Decimal("0")
    row = (
        ultimo_precio_compra_por_ids([int(producto.pk)])
        if getattr(producto, "pk", None)
        else {}
    )
    return row.get(int(producto.pk), Decimal("0"))


def ultimo_precio_compra_por_ids(product_ids: Iterable[int]) -> dict[int, Decimal]:
    ids = list(dict.fromkeys(int(i) for i in product_ids))
    if not ids:
        return {}
    movs = (
        Movimientos_inventario.objects.filter(
            id_inventario__id_producto_id__in=ids,
            tipo_movimiento=_TIPO_ENTRADA,
        )
        .exclude(costo_unitario__isnull=True)
        .order_by("id_inventario__id_producto_id", "-fecha_hora", "-id_movimiento")
        .values("id_inventario__id_producto_id", "costo_unitario")
    )
    out: dict[int, Decimal] = {}
    for row in movs:
        pid = int(row["id_inventario__id_producto_id"])
        if pid not in out:
            costo = row["costo_unitario"]
            if costo is not None:
                out[pid] = costo
    return out
