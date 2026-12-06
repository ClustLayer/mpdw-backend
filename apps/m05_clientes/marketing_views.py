"""API de autorización de marketing (sin exposición en panel web)."""

from __future__ import annotations

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.m01_identidad.permissions import HasDynamicPermission
from apps.m05_clientes.models import (
    FINALIDAD_MARKETING,
    VERSION_TEXTO_PENDIENTE,
    ClienteAutorizacionMarketing,
    Clientes,
)
from contratos.dtos import AuthContext
from contratos.excepciones import ReglaNegocioError

PERM = ("clientes", "Editar")


def _ctx(request: Request) -> AuthContext:
    ctx = getattr(request, "auth_context", None)
    if not isinstance(ctx, AuthContext):
        raise ReglaNegocioError("No autenticado.", codigo="NO_AUTORIZADO")
    return ctx


class ClienteMarketingAutorizarView(APIView):
    def get_permissions(self):
        self.required_permission = PERM
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="cliente_marketing_autorizar")
    def post(self, request: Request, pk: int) -> Response:
        try:
            _ctx(request)
            if not Clientes.objects.filter(pk=pk, estado=True).exists():
                return Response({"mensaje": "Cliente no encontrado."}, status=404)
            body = request.data if isinstance(request.data, dict) else {}
            canal = str(body.get("canal") or "whatsapp")[:30]
            ClienteAutorizacionMarketing.objects.filter(
                id_cliente_id=pk, finalidad=FINALIDAD_MARKETING, activa=True
            ).update(activa=False, fecha_revocacion=timezone.now())
            row = ClienteAutorizacionMarketing.objects.create(
                id_cliente_id=pk,
                finalidad=FINALIDAD_MARKETING,
                version_texto=str(body.get("version_texto") or VERSION_TEXTO_PENDIENTE)[:80],
                canal=canal,
                activa=True,
            )
            return Response({"id_autorizacion": row.id_autorizacion, "activa": True})
        except ReglaNegocioError as exc:
            return Response({"codigo": exc.codigo, "mensaje": exc.mensaje}, status=403)


class ClienteMarketingRevocarView(APIView):
    def get_permissions(self):
        self.required_permission = PERM
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="cliente_marketing_revocar")
    def post(self, request: Request, pk: int) -> Response:
        _ctx(request)
        updated = ClienteAutorizacionMarketing.objects.filter(
            id_cliente_id=pk, finalidad=FINALIDAD_MARKETING, activa=True
        ).update(activa=False, fecha_revocacion=timezone.now())
        if not updated:
            return Response({"mensaje": "No había autorización activa."}, status=404)
        return Response({"activa": False, "revocada": True})