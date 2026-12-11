"""Genera volumen de datos para visualizar analítica (solo DEBUG)."""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.m01_identidad.models import Usuarios
from apps.m02_sedes.models import Sedes
from apps.m03_catalogo.models import Categorias_producto, Marcas, Productos, Tipos_producto
from apps.m04_inventario.models import Inventarios, Movimientos_inventario
from apps.m06_ventas.models import Detalle_factura, Facturas, Metodos_pago, Tipos_venta
from apps.m08_caja.models import (
    Ahorros,
    Categorias_movimiento,
    Cuentas_bancarias,
    Entregas_dinero,
    Gastos_caja,
    Reportes_diarios,
    Transferencias_caja,
)


class Command(BaseCommand):
    help = "Semilla masiva: productos (común/artístico), facturas y caja para analítica."

    def add_arguments(self, parser):
        parser.add_argument("--facturas", type=int, default=900, help="Facturas aproximadas a generar")
        parser.add_argument("--force", action="store_true")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Solo con DEBUG=True.")
        target = int(options["facturas"])
        if Facturas.objects.filter(serie__startswith="AN").count() >= target and not options["force"]:
            self.stdout.write("Ya hay datos AN-*; use --force.")
            return

        user = Usuarios.objects.filter(id_rol__nombre__icontains="admin").first() or Usuarios.objects.first()
        if not user:
            raise CommandError("No hay usuarios.")

        sedes = list(Sedes.objects.filter(estado=True).order_by("id_sede")[:2])
        if not sedes:
            raise CommandError("No hay sedes.")

        tipo_comun, _ = Tipos_producto.objects.get_or_create(
            nombre="Producto terminado",
            defaults={"afecta_venta_diaria": True, "es_base": True, "estado": True},
        )
        Tipos_producto.objects.filter(pk=tipo_comun.pk).update(afecta_venta_diaria=True)
        tipo_art, _ = Tipos_producto.objects.get_or_create(
            nombre="Artístico",
            defaults={"afecta_venta_diaria": False, "estado": True},
        )
        Tipos_producto.objects.filter(pk=tipo_art.pk).update(afecta_venta_diaria=False)

        cat_vin, _ = Categorias_producto.objects.get_or_create(nombre="Vinilos", defaults={"estado": True})
        cat_arte, _ = Categorias_producto.objects.get_or_create(
            nombre="Cuadros artísticos", defaults={"estado": True}
        )
        cat_var, _ = Categorias_producto.objects.get_or_create(
            nombre="Esmaltes y pinturas", defaults={"estado": True}
        )
        marca, _ = Marcas.objects.get_or_create(nombre="Diana", defaults={"estado": True})
        tipo_venta, _ = Tipos_venta.objects.get_or_create(nombre="Mostrador", defaults={"estado": True})
        Metodos_pago.objects.get_or_create(nombre="Efectivo", defaults={"estado": True})

        comunes = self._ensure_products("AN-COM-", 120, tipo_comun, [cat_vin, cat_var], marca, 15_000, 95_000)
        artisticos = self._ensure_products("AN-ART-", 50, tipo_art, [cat_arte], marca, 80_000, 380_000)

        for sede in sedes:
            inv_bulk = []
            for p in comunes + artisticos:
                if not Inventarios.objects.filter(id_sede=sede, id_producto=p).exists():
                    inv_bulk.append(
                        Inventarios(
                            id_sede=sede,
                            id_producto=p,
                            cantidad_actual=Decimal(random.randint(8, 70)),
                        )
                    )
            if inv_bulk:
                Inventarios.objects.bulk_create(inv_bulk, ignore_conflicts=True)

        cat_gasto = Categorias_movimiento.objects.filter(tipo_movimiento="Gasto", estado=True).first()
        if not cat_gasto:
            cat_gasto = Categorias_movimiento.objects.create(
                nombre="Operación tienda", tipo_movimiento="Gasto", estado=True
            )
        cat_transf, _ = Categorias_movimiento.objects.get_or_create(
            nombre="Depósito banco demo",
            defaults={"tipo_movimiento": "Transferencia", "estado": True},
        )
        cat_aho, _ = Categorias_movimiento.objects.get_or_create(
            nombre="Ahorro caja demo",
            defaults={"tipo_movimiento": "Ahorro", "estado": True},
        )
        cuenta, _ = Cuentas_bancarias.objects.get_or_create(
            numero="000-AN-DEMO",
            defaults={
                "nombre": "Cuenta demo analítica",
                "banco": "Bancolombia",
                "tipo_cuenta": "Nequi",
                "estado": True,
            },
        )

        random.seed(42)
        start, end = date(2025, 1, 1), date(2026, 12, 5)
        days = (end - start).days + 1
        per_day = max(1, target // max(1, days * len(sedes)))
        serie = Facturas.objects.count() + 1

        for sede in sedes:
            fac_batch: list[Facturas] = []
            lineas_batch: list[list[tuple[Productos, Decimal, int]]] = []
            rep_cache: dict[date, Reportes_diarios] = {}

            for offset in range(days):
                dia = start + timedelta(days=offset)
                if dia.weekday() == 6 and random.random() < 0.4:
                    continue
                for _ in range(per_day + random.randint(0, 2)):
                    serie += 1
                    dt = timezone.make_aware(
                        datetime(dia.year, dia.month, dia.day, random.randint(8, 19), random.randint(0, 59))
                    )
                    lineas = self._lineas(comunes, artisticos)
                    subtotal = sum((pv * Decimal(q) for _, pv, q in lineas), Decimal(0))
                    fac_batch.append(
                        Facturas(
                            id_sede=sede,
                            serie=f"AN{str(sede.id_sede).zfill(2)}",
                            numero_factura=str(serie).zfill(8),
                            id_usuario=user,
                            id_tipo_venta=tipo_venta,
                            subtotal=subtotal,
                            total=subtotal,
                            estado="EMITIDA",
                            fecha_hora=dt,
                        )
                    )
                    lineas_batch.append(lineas)

                if len(fac_batch) >= 80:
                    self._flush_facturas(fac_batch, lineas_batch)
                    fac_batch, lineas_batch = [], []

                if dia.weekday() < 6 and random.random() < 0.75:
                    rep = rep_cache.get(dia)
                    if not rep:
                        rep, _ = Reportes_diarios.objects.get_or_create(
                            id_sede=sede,
                            fecha=dia,
                            defaults={
                                "base_inicial": Decimal("150000"),
                                "id_usuario_apertura": user,
                                "estado": "CERRADO",
                            },
                        )
                        rep_cache[dia] = rep
                    if rep.estado == "ABIERTO":
                        continue
                    if not Gastos_caja.objects.filter(id_reporte_diario=rep).exists():
                        Gastos_caja.objects.create(
                            id_reporte_diario=rep,
                            id_categoria=cat_gasto,
                            valor=Decimal(random.randint(12_000, 160_000)),
                            descripcion="Gasto operativo demo",
                            id_usuario=user,
                        )
                    if random.random() < 0.35:
                        Entregas_dinero.objects.create(
                            id_reporte_diario=rep,
                            valor=Decimal(random.randint(20_000, 280_000)),
                            descripcion="Entrega demo analítica",
                            id_usuario=user,
                        )
                    if random.random() < 0.25:
                        Transferencias_caja.objects.create(
                            id_reporte_diario=rep,
                            id_categoria=cat_transf,
                            id_cuenta_bancaria=cuenta,
                            valor=Decimal(random.randint(50_000, 420_000)),
                            referencia=f"AN-{dia.isoformat()}",
                            id_usuario=user,
                        )
                    if random.random() < 0.2:
                        Ahorros.objects.create(
                            id_reporte_diario=rep,
                            id_categoria=cat_aho,
                            valor=Decimal(random.randint(5_000, 95_000)),
                            descripcion="Ahorro demo",
                            id_usuario=user,
                        )
                    if random.random() < 0.4:
                        inv_row = (
                            Inventarios.objects.filter(id_sede=sede, id_producto__in=comunes[:30])
                            .order_by("?")
                            .first()
                        )
                        if inv_row:
                            movs = Movimientos_inventario(
                                id_inventario=inv_row,
                                tipo_movimiento="entrada_compra",
                                cantidad=Decimal(random.randint(3, 18)),
                                motivo="Compra demo analítica",
                                referencia=f"AN-INV-{dia.isoformat()}",
                                costo_unitario=Decimal(
                                    random.randint(5_000, max(6_000, int(inv_row.id_producto.precio_venta)))
                                ),
                                id_usuario=user,
                            )
                            Movimientos_inventario.objects.bulk_create([movs])
                            Movimientos_inventario.objects.filter(
                                id_inventario=inv_row,
                                referencia=movs.referencia,
                            ).update(
                                fecha_hora=timezone.make_aware(
                                    datetime(dia.year, dia.month, dia.day, 7, random.randint(0, 59))
                                )
                            )

            if fac_batch:
                self._flush_facturas(fac_batch, lineas_batch)

        self._seed_interacciones()
        self.stdout.write(self.style.SUCCESS(f"Semilla analítica OK ({Facturas.objects.count()} facturas totales)."))

    def _flush_facturas(
        self,
        fac_batch: list[Facturas],
        lineas_batch: list[list[tuple[Productos, Decimal, int]]],
    ) -> None:
        fechas = {f.numero_factura: f.fecha_hora for f in fac_batch}
        Facturas.objects.bulk_create(fac_batch)
        nums = [f.numero_factura for f in fac_batch]
        to_fix = [
            Facturas(id_factura=fid, fecha_hora=fechas[num], numero_factura=num)
            for num, fid in Facturas.objects.filter(numero_factura__in=nums).values_list(
                "numero_factura", "id_factura"
            )
            if num in fechas
        ]
        if to_fix:
            Facturas.objects.bulk_update(to_fix, ["fecha_hora"], batch_size=500)
        id_by_num = dict(Facturas.objects.filter(numero_factura__in=nums).values_list("numero_factura", "id_factura"))
        from apps.m03_catalogo.precio_compra import ultimo_precio_compra_por_ids

        all_pids = [p.id_producto for _fac, lineas in zip(fac_batch, lineas_batch, strict=True) for p, _pv, _q in lineas]
        costos = ultimo_precio_compra_por_ids(all_pids)
        detalles: list[Detalle_factura] = []
        for fac, lineas in zip(fac_batch, lineas_batch, strict=True):
            fid = id_by_num.get(fac.numero_factura)
            if not fid:
                continue
            for p, pv, q in lineas:
                detalles.append(
                    Detalle_factura(
                        id_factura_id=fid,
                        id_producto=p,
                        cantidad=Decimal(q),
                        precio_unitario=pv,
                        costo_unitario=costos.get(p.id_producto, Decimal("0")),
                        subtotal=pv * Decimal(q),
                    )
                )
        if detalles:
            Detalle_factura.objects.bulk_create(detalles, batch_size=500)

    def _lineas(
        self, comunes: list[Productos], artisticos: list[Productos]
    ) -> list[tuple[Productos, Decimal, int]]:
        r = random.random()
        if r < 0.15 and artisticos:
            p = random.choice(artisticos)
            return [(p, p.precio_venta, random.randint(1, 2))]
        if r < 0.28 and artisticos:
            p1, p2 = random.choice(comunes), random.choice(artisticos)
            return [
                (p1, p1.precio_venta, random.randint(1, 3)),
                (p2, p2.precio_venta, 1),
            ]
        return [
            (p := random.choice(comunes), p.precio_venta, random.randint(1, 4))
            for _ in range(random.randint(1, 3))
        ]

    def _ensure_products(
        self,
        prefix: str,
        n: int,
        tipo: Tipos_producto,
        cats: list[Categorias_producto],
        marca: Marcas,
        pmin: int,
        pmax: int,
    ) -> list[Productos]:
        out: list[Productos] = []
        for i in range(1, n + 1):
            code = f"{prefix}{i:04d}"
            p, _ = Productos.objects.get_or_create(
                codigo_producto=code,
                defaults={
                    "nombre": f"Demo {tipo.nombre} {i}",
                    "precio_venta": Decimal(random.randint(pmin, pmax)),
                    "id_categoria": random.choice(cats),
                    "id_marca": marca,
                    "id_tipo_producto": tipo,
                    "stock_minimo": random.randint(2, 6),
                    "estado": True,
                },
            )
            out.append(p)
        return out

    def _seed_interacciones(self) -> None:
        from datetime import UTC

        from apps.m13_plataforma.observability.constants import COLECCION_INTERACCIONES
        from apps.m13_plataforma.observability.mongo_client import build_store

        store = build_store("MONGODB_INTERACTIONS_URI") or build_store("MONGODB_GENERAL_URI")
        if not store:
            return
        start, end = date(2025, 1, 1), date(2026, 12, 5)
        span = (end - start).days + 1
        docs = []
        for i in range(2400):
            day = start + timedelta(days=(i * 11) % span)
            dt = timezone.make_aware(datetime(day.year, day.month, day.day, 10 + (i % 10), i % 60))
            boton = random.choice(["page_view", "page_view", "page_view", "whatsapp_cart", "whatsapp_promo"])
            promo = random.randint(1, 12) if boton == "whatsapp_promo" else None
            docs.append(
                {
                    "boton": boton,
                    "pantalla": "home",
                    "ruta": "home",
                    "evento": boton,
                    "id_promocion": promo,
                    "fecha_hora": dt.astimezone(UTC).isoformat(),
                    "id_correlacion": "seed-analytics",
                }
            )
        for start_i in range(0, len(docs), 300):
            store.insert_many(COLECCION_INTERACCIONES, docs[start_i : start_i + 300])
