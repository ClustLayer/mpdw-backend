"""Asigna proveedores SUPER/ATLAS/EVERY/MACAR a entradas de compra sin proveedor."""

from __future__ import annotations

import random

from django.core.management.base import BaseCommand

from apps.m04_inventario.models import Movimientos_inventario
from apps.m14_proveedores.models import Proveedores

NOMBRES = ("SUPER", "ATLAS", "EVERY", "MACAR")


class Command(BaseCommand):
    help = "Vincula proveedores principales a movimientos entrada_compra."

    def handle(self, *args, **options):
        provs = list(Proveedores.objects.filter(nombre__in=NOMBRES, estado=True))
        if len(provs) < 1:
            self.stderr.write("No hay proveedores principales; ejecute migraciones m14.")
            return
        random.seed(42)
        qs = Movimientos_inventario.objects.filter(
            tipo_movimiento="entrada_compra",
            id_proveedor__isnull=True,
        )
        n = 0
        for mov in qs.iterator(chunk_size=500):
            mov.id_proveedor = random.choice(provs)
            mov.save(update_fields=["id_proveedor"])
            n += 1
        self.stdout.write(self.style.SUCCESS(f"Proveedor asignado en {n} entradas."))
