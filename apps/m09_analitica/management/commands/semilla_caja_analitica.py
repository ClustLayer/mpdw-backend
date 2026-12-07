"""Añade entregas, transferencias y ahorros a reportes diarios existentes (demo)."""

from __future__ import annotations

import random
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.m01_identidad.models import Usuarios
from apps.m08_caja.models import (
    Ahorros,
    Categorias_movimiento,
    Cuentas_bancarias,
    Entregas_dinero,
    Reportes_diarios,
    Transferencias_caja,
)


class Command(BaseCommand):
    help = "Completa movimientos de caja en reportes del rango analítica."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Solo con DEBUG=True.")
        user = Usuarios.objects.filter(id_rol__nombre__icontains="admin").first() or Usuarios.objects.first()
        if not user:
            raise CommandError("Sin usuario.")
        cat_transf, _ = Categorias_movimiento.objects.get_or_create(
            nombre="Depósito banco demo",
            defaults={"tipo_movimiento": "Transferencia", "estado": True},
        )
        cat_aho, _ = Categorias_movimiento.objects.get_or_create(
            nombre="Ahorro caja demo",
            defaults={"tipo_movimiento": "Ahorro", "estado": True},
        )
        cuenta = Cuentas_bancarias.objects.filter(estado=True).first()
        if not cuenta:
            cuenta, _ = Cuentas_bancarias.objects.get_or_create(
                numero="000-AN-DEMO",
                defaults={
                    "nombre": "Cuenta demo analítica",
                    "banco": "Bancolombia",
                    "tipo_cuenta": "Nequi",
                    "estado": True,
                },
            )
        random.seed(99)
        reps = Reportes_diarios.objects.filter(fecha__gte=date(2025, 1, 1), fecha__lte=date(2026, 12, 5))
        n = 0
        for rep in reps.iterator(chunk_size=200):
            if Entregas_dinero.objects.filter(id_reporte_diario=rep).exists():
                continue
            if random.random() < 0.4:
                Entregas_dinero.objects.create(
                    id_reporte_diario=rep,
                    valor=Decimal(random.randint(15_000, 300_000)),
                    descripcion="Entrega operativa demo",
                    id_usuario=user,
                )
                n += 1
            if random.random() < 0.3:
                Transferencias_caja.objects.create(
                    id_reporte_diario=rep,
                    id_categoria=cat_transf,
                    id_cuenta_bancaria=cuenta,
                    valor=Decimal(random.randint(40_000, 500_000)),
                    referencia=f"EXT-{rep.fecha.isoformat()}",
                    id_usuario=user,
                )
                n += 1
            if random.random() < 0.25:
                Ahorros.objects.create(
                    id_reporte_diario=rep,
                    id_categoria=cat_aho,
                    valor=Decimal(random.randint(8_000, 120_000)),
                    descripcion="Ahorro demo",
                    id_usuario=user,
                )
                n += 1
        self.stdout.write(self.style.SUCCESS(f"Movimientos de caja añadidos ({n} registros)."))
