# ==============================================================================
# Repositorio y Adaptador de Ventas - MPDW
# SAD Ref: M06, ADR-001, §6.5
# ==============================================================================
from datetime import date
from decimal import Decimal

from django.db.models import Sum

from apps.m06_ventas.models import Facturas, Pagos
from contratos.puertos.ventas import SalesReadPort


def _clasificar_metodo(nombre: str) -> str:
    n = (nombre or "").lower()
    if "efect" in n or "cash" in n:
        return "efectivo"
    if "tarj" in n or "card" in n or "dataf" in n:
        return "tarjeta"
    if "transf" in n or "nequi" in n or "banco" in n:
        return "transferencia"
    return "otro"


class SalesReadAdapter(SalesReadPort):
    """Implementa el puerto inter-módulo SalesReadPort para el módulo de caja M08."""

    def _facturas_jornada(self, id_sede: int, fecha: date):
        return Facturas.objects.filter(
            id_sede_id=id_sede,
            fecha_hora__date=fecha,
            estado="EMITIDA",
        )

    def total_ventas_efectivo_jornada(self, id_sede: int, fecha: date) -> Decimal:
        resumen = self.resumen_pagos_jornada(id_sede, fecha)
        efectivo = resumen["efectivo"]
        return efectivo if isinstance(efectivo, Decimal) else Decimal(efectivo)

    def resumen_pagos_jornada(self, id_sede: int, fecha: date) -> dict[str, Decimal | int]:
        facturas = self._facturas_jornada(id_sede, fecha)
        cantidad = facturas.count()
        ids = list(facturas.values_list("id_factura", flat=True))
        efectivo = tarjeta = transferencia = Decimal("0.00")
        if ids:
            for row in (
                Pagos.objects.filter(id_factura_id__in=ids)
                .select_related("id_metodo_pago")
                .values("id_metodo_pago__nombre")
                .annotate(total=Sum("valor"))
            ):
                bucket = _clasificar_metodo(row.get("id_metodo_pago__nombre") or "")
                val = row["total"] or Decimal("0")
                if bucket == "efectivo":
                    efectivo += val
                elif bucket == "tarjeta":
                    tarjeta += val
                elif bucket == "transferencia":
                    transferencia += val
                else:
                    efectivo += val
        if cantidad and efectivo == 0 and tarjeta == 0 and transferencia == 0:
            total_fac = facturas.aggregate(t=Sum("total"))["t"] or Decimal("0")
            efectivo = total_fac
        return {
            "cantidad": cantidad,
            "efectivo": efectivo,
            "tarjeta": tarjeta,
            "transferencia": transferencia,
        }

