"""Completa cierres de jornada recientes con efectivo declarado (demo)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.m08_caja.caja_epic11_service import CajaEpic11Service
from apps.m08_caja.models import Reportes_diarios


class Command(BaseCommand):
    help = "Recalcula y cierra jornadas CERRADAS de los últimos N días con cuadre coherente."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=14)

    def handle(self, *args, **options):
        svc = CajaEpic11Service()
        hoy = timezone.localdate()
        desde = hoy - timedelta(days=int(options["dias"]))
        qs = Reportes_diarios.objects.filter(fecha__gte=desde, estado="CERRADO").order_by("-fecha")
        n = 0
        for r in qs.iterator(chunk_size=100):
            r = svc._recalcular_totales(r)
            esperado = r.efectivo_esperado or Decimal("0")
            if r.efectivo_declarado is None:
                r.efectivo_declarado = esperado
                r.diferencia = Decimal("0")
                r.save(update_fields=["efectivo_declarado", "diferencia", "efectivo_esperado"])
                n += 1
        self.stdout.write(self.style.SUCCESS(f"Jornadas actualizadas: {n}"))
