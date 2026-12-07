from django.urls import path

from apps.m05_clientes.admin_views import (
    ClienteAdminDetailView,
    ClienteAdminListCreateView,
    ClienteHistorialView,
    ClienteTelefonoCheckView,
    ExportarClientesView,
    ImportarClientesView,
    PlantillaClientesView,
    TipoClienteAdminView,
    TipoClienteDetalleView,
)
from apps.m05_clientes.marketing_views import (
    ClienteMarketingAutorizarView,
    ClienteMarketingRevocarView,
)

urlpatterns = [
    path("exportar/", ExportarClientesView.as_view(), name="clientes-exportar"),
    path("importar/", ImportarClientesView.as_view(), name="clientes-importar"),
    path("plantilla/", PlantillaClientesView.as_view(), name="clientes-plantilla"),
    path("", ClienteAdminListCreateView.as_view(), name="clientes-admin"),
    path("verificar-telefono/", ClienteTelefonoCheckView.as_view(), name="clientes-verificar-telefono"),
    path("tipos/", TipoClienteAdminView.as_view(), name="tipos-cliente"),
    path("tipos/<int:pk>/", TipoClienteDetalleView.as_view(), name="tipos-cliente-detalle"),
    path("<int:pk>/", ClienteAdminDetailView.as_view(), name="cliente-admin-detalle"),
    path("<int:pk>/historial/", ClienteHistorialView.as_view(), name="cliente-historial"),
    path(
        "<int:pk>/marketing/autorizar/",
        ClienteMarketingAutorizarView.as_view(),
        name="cliente-marketing-autorizar",
    ),
    path(
        "<int:pk>/marketing/revocar/",
        ClienteMarketingRevocarView.as_view(),
        name="cliente-marketing-revocar",
    ),
]
