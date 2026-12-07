"""Reasigna datos operativos a las dos primeras sedes activas y desactiva el resto."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.m02_sedes.models import Sedes
from apps.m04_inventario.models import Inventarios, Movimientos_inventario
from apps.m06_ventas.models import Facturas
from apps.m08_caja.models import Reportes_diarios


class Command(BaseCommand):
    help = "Mantiene solo 2 sedes activas; mueve ventas, caja e inventario a ellas."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Solo muestra conteos sin escribir.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        activas = list(Sedes.objects.filter(estado=True).order_by("id_sede"))
        if len(activas) < 2:
            raise CommandError("Se necesitan al menos 2 sedes activas en el catálogo.")
        keep = activas[:2]
        extras = activas[2:]
        if not extras:
            self.stdout.write("Ya hay 2 o menos sedes activas; nada que consolidar.")
            return
        target_ids = [s.id_sede for s in keep]
        plan = []
        for extra in extras:
            tid = target_ids[extra.id_sede % 2]
            plan.append((extra, tid))
        dry = options["dry_run"]
        for extra, tid in plan:
            fac_n = Facturas.objects.filter(id_sede_id=extra.id_sede).count()
            rep_n = Reportes_diarios.objects.filter(id_sede_id=extra.id_sede).count()
            inv_n = Inventarios.objects.filter(id_sede_id=extra.id_sede).count()
            self.stdout.write(
                f"Sede {extra.id_sede} ({extra.nombre}) -> {tid}: "
                f"{fac_n} facturas, {rep_n} jornadas, {inv_n} inventarios"
            )
            if dry:
                continue
            Facturas.objects.filter(id_sede_id=extra.id_sede).update(id_sede_id=tid)
            Reportes_diarios.objects.filter(id_sede_id=extra.id_sede).update(id_sede_id=tid)
            for inv in Inventarios.objects.filter(id_sede_id=extra.id_sede).select_related("id_producto"):
                dest, created = Inventarios.objects.get_or_create(
                    id_sede_id=tid,
                    id_producto_id=inv.id_producto_id,
                    defaults={"cantidad_actual": inv.cantidad_actual},
                )
                if not created:
                    dest.cantidad_actual += inv.cantidad_actual
                    dest.save(update_fields=["cantidad_actual"])
                Movimientos_inventario.objects.filter(id_inventario_id=inv.id_inventario).update(
                    id_inventario_id=dest.id_inventario
                )
                inv.delete()
            extra.estado = False
            extra.save(update_fields=["estado"])
        if not dry:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Consolidado en sedes {keep[0].nombre} ({keep[0].id_sede}) y "
                    f"{keep[1].nombre} ({keep[1].id_sede}); {len(extras)} sede(s) desactivada(s)."
                )
            )
