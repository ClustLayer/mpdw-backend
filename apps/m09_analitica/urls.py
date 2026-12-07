from django.urls import path

from apps.m09_analitica.views import (
    AnaliticaClientesSegmentosView,
    AnaliticaClientesTopView,
    AnaliticaEstadoView,
    AnaliticaLimpiarView,
    AnaliticaProcesarView,
    AnaliticaReportePdfView,
    AnaliticaReporteView,
    InteraccionesBatchView,
)

urlpatterns = [
    path("interacciones/", InteraccionesBatchView.as_view(), name="analitica-interacciones"),
    path("estado/", AnaliticaEstadoView.as_view(), name="analitica-estado"),
    path("reporte/", AnaliticaReporteView.as_view(), name="analitica-reporte"),
    path("reporte.pdf/", AnaliticaReportePdfView.as_view(), name="analitica-reporte-pdf"),
    path("procesar/", AnaliticaProcesarView.as_view(), name="analitica-procesar"),
    path("limpiar/", AnaliticaLimpiarView.as_view(), name="analitica-limpiar"),
    path("clientes/segmentos/", AnaliticaClientesSegmentosView.as_view(), name="analitica-clientes-segmentos"),
    path("clientes/top/", AnaliticaClientesTopView.as_view(), name="analitica-clientes-top"),
]
