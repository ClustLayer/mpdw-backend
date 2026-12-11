"""Reasigna fecha_hora en facturas AN-* (bulk_create ignora auto_now_add)."""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.m06_ventas.models import Facturas


class Command(BaseCommand):
    help = "Distribuye fecha_hora de facturas semilla AN en 2025-01-01 … 2026-12-05."

    def add_arguments(self, parser):
        parser.add_argument(
            "--sitio",
            action="store_true",
            help="Además, inserta interacciones Mongo repartidas en el mismo rango.",
        )

    def handle(self, *args, **options):
        ids = list(
            Facturas.objects.filter(serie__startswith="AN")
            .order_by("id_factura")
            .values_list("id_factura", flat=True)
        )
        if not ids:
            self.stdout.write("No hay facturas AN-*.")
            return
        start, end = date(2025, 1, 1), date(2026, 12, 5)
        span = (end - start).days + 1
        random.seed(42)
        updates: list[Facturas] = []
        for i, fid in enumerate(ids):
            day = start + timedelta(days=(i * 13 + random.randint(0, 6)) % span)
            if day.weekday() == 6 and random.random() < 0.35:
                day = day - timedelta(days=1)
            hour = 8 + (i % 12)
            minute = (i * 7) % 60
            dt = timezone.make_aware(datetime(day.year, day.month, day.day, hour, minute))
            updates.append(Facturas(id_factura=fid, fecha_hora=dt))
            if len(updates) >= 400:
                Facturas.objects.bulk_update(updates, ["fecha_hora"], batch_size=400)
                updates.clear()
        if updates:
            Facturas.objects.bulk_update(updates, ["fecha_hora"], batch_size=400)
        self.stdout.write(self.style.SUCCESS(f"Fechas actualizadas en {len(ids)} facturas."))
        if options.get("sitio"):
            from apps.m09_analitica.management.commands.seed_analytics_volumen import (
                Command as SeedCmd,
            )

            try:
                SeedCmd()._seed_interacciones()
                self.stdout.write(self.style.SUCCESS("Interacciones de sitio sembradas."))
            except Exception as exc:
                self.stdout.write(self.style.WARNING(f"Mongo no disponible ({exc}); use sitio demo en DEBUG."))
