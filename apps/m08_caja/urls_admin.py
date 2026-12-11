from django.urls import path

from apps.m08_caja.admin_views import CuentaDetailView, CuentasActivasView, CuentasListCreateView
from apps.m08_caja.epic11_admin_views import (
    AdicionesView,
    AdjuntosMovimientoView,
    CategoriaDetailView,
    CategoriasListCreateView,
    ConceptoDetailView,
    ConceptosListCreateView,
    CorregirMovimientoView,
    EntregasView,
    GastosAhorrosView,
    HistorialDetalleView,
    HistorialExportView,
    HistorialJornadasView,
    HistorialPdfView,
    JornadaActualView,
    JornadaAperturaView,
    JornadaBaseInicialView,
    ReporteCierreView,
    ReporteCuadreView,
    ReporteReaperturaView,
    TransferenciasView,
    VentaRegistradaView,
)

urlpatterns = [
    path("cuentas/activas/", CuentasActivasView.as_view(), name="cuentas-activas"),
    path("cuentas/", CuentasListCreateView.as_view(), name="cuentas-list-create"),
    path("cuentas/<int:id_cuenta>/", CuentaDetailView.as_view(), name="cuentas-detalle"),
    path("categorias/", CategoriasListCreateView.as_view(), name="caja-categorias"),
    path("categorias/<int:pk>/", CategoriaDetailView.as_view(), name="caja-categoria-detalle"),
    path("conceptos/", ConceptosListCreateView.as_view(), name="caja-conceptos"),
    path("conceptos/<int:pk>/", ConceptoDetailView.as_view(), name="caja-concepto-detalle"),
    path("jornada/apertura/", JornadaAperturaView.as_view(), name="caja-jornada-apertura"),
    path(
        "jornada/base-inicial/", JornadaBaseInicialView.as_view(), name="caja-jornada-base-inicial"
    ),
    path("jornada/actual/", JornadaActualView.as_view(), name="caja-jornada-actual"),
    path("movimientos/gastos-ahorros/", GastosAhorrosView.as_view(), name="caja-gastos-ahorros"),
    path("movimientos/transferencias/", TransferenciasView.as_view(), name="caja-transferencias"),
    path("adiciones/", AdicionesView.as_view(), name="caja-adiciones"),
    path("entregas/", EntregasView.as_view(), name="caja-entregas"),
    path(
        "movimientos/<str:tipo>/<int:pk>/corregir/",
        CorregirMovimientoView.as_view(),
        name="caja-corregir-movimiento",
    ),
    path("adjuntos/", AdjuntosMovimientoView.as_view(), name="caja-adjuntos"),
    path("reporte/venta-registrada/", VentaRegistradaView.as_view(), name="caja-venta-registrada"),
    path("reporte/cuadre/", ReporteCuadreView.as_view(), name="caja-cuadre"),
    path("reporte/cierre/", ReporteCierreView.as_view(), name="caja-cierre"),
    path("reporte/reapertura/", ReporteReaperturaView.as_view(), name="caja-reapertura"),
    path("historial/", HistorialJornadasView.as_view(), name="caja-historial"),
    path("historial/<int:id_reporte>/", HistorialDetalleView.as_view(), name="caja-historial-detalle"),
    path("historial/<int:id_reporte>/pdf/", HistorialPdfView.as_view(), name="caja-historial-pdf"),
    path("historial/export/", HistorialExportView.as_view(), name="caja-historial-export"),
]
