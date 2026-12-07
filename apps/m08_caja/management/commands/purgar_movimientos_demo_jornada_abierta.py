"""Elimina movimientos de demostración en jornadas ABIERTAS (solo DEBUG)."""

from __future__ import annotations

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.m08_caja.models import Ahorros, Gastos_caja, Reportes_diarios, Transferencias_caja


class Command(BaseCommand):
    help = "Quita gastos/ahorros/transferencias demo de jornadas abiertas."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Solo con DEBUG=True.")
        reps = Reportes_diarios.objects.filter(estado="ABIERTO")
        rid = list(reps.values_list("id_reporte_diario", flat=True))
        if not rid:
            self.stdout.write("Sin jornadas abiertas.")
            return
        demo = Q(descripcion__icontains="demo") | Q(descripcion__icontains="demostracion")
        g = Gastos_caja.objects.filter(id_reporte_diario_id__in=rid).filter(demo).delete()[0]
        a = Ahorros.objects.filter(id_reporte_diario_id__in=rid).filter(demo).delete()[0]
        t = Transferencias_caja.objects.filter(id_reporte_diario_id__in=rid).filter(
            Q(observaciones__icontains="demo") | Q(referencia__icontains="DEMO")
        ).delete()[0]
        self.stdout.write(self.style.SUCCESS(f"Eliminados demo: gastos={g}, ahorros={a}, transf={t}"))
