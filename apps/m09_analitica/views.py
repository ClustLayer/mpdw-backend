from __future__ import annotations

import logging

from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.m01_identidad.permissions import HasDynamicPermission
from apps.m09_analitica.mensajes import MSG_CUOTA, MSG_SIN_PROCESAR
from apps.m09_analitica.pdf_render import render_pdf_html
from apps.m09_analitica.services import AnaliticaService
from apps.m13_plataforma.observability.interactions_service import registrar_lote
from contratos.dtos import AuthContext
from contratos.excepciones import ReglaNegocioError

PERM_VER = ("analitica", "Consultar")
PERM_PDF = ("analitica", "Exportar")

logger = logging.getLogger(__name__)


def _ctx(request: Request) -> AuthContext:
    ctx = getattr(request, "auth_context", None)
    if not isinstance(ctx, AuthContext):
        raise ReglaNegocioError("Contexto de autenticacion ausente.", codigo="NO_AUTORIZADO")
    return ctx


def _err(exc: ReglaNegocioError, request: Request) -> Response:
    code: int = status.HTTP_400_BAD_REQUEST
    if exc.codigo in {"NO_AUTORIZADO", "SEDE_PROHIBIDA"}:
        code = status.HTTP_403_FORBIDDEN
    elif exc.codigo == "CUOTA_PROCESAR":
        code = status.HTTP_429_TOO_MANY_REQUESTS
    headers = {}
    if exc.codigo == "CUOTA_PROCESAR":
        for item in exc.detalles:
            if isinstance(item, dict) and item.get("retryAfter"):
                headers["Retry-After"] = str(item["retryAfter"])
                break
    return Response(
        {
            "codigo": exc.codigo,
            "mensaje": exc.mensaje,
            "detalles": exc.detalles,
            "idCorrelacion": getattr(request, "correlation_id", ""),
        },
        status=code,
        headers=headers,
    )


def _qp(request: Request) -> tuple[str | None, str | None, str | None]:
    return (
        request.query_params.get("sede"),
        request.query_params.get("desde"),
        request.query_params.get("hasta"),
    )


class InteraccionesBatchView(APIView):
    """Lote de clics (público + autenticado). Sin texto libre de formularios."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(operation_id="analitica_interacciones_batch")
    def post(self, request: Request) -> Response:
        body = request.data if isinstance(request.data, dict) else {}
        eventos = body.get("interacciones") or body.get("eventos") or body.get("items") or []
        if not isinstance(eventos, list):
            return Response({"mensaje": "Formato inválido.", "codigo": "PAYLOAD_INVALIDO"}, status=400)
        ctx = getattr(request, "auth_context", None)
        id_usuario = ctx.id_usuario if isinstance(ctx, AuthContext) else None
        resultado = registrar_lote(
            id_usuario=id_usuario,
            eventos=eventos,
            id_correlacion=str(getattr(request, "correlation_id", "") or body.get("id_correlacion") or ""),
        )
        return Response(resultado)


class AnaliticaEstadoView(APIView):
    def get_permissions(self):
        self.required_permission = PERM_VER
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="analitica_estado")
    def get(self, request: Request) -> Response:
        try:
            _ctx(request)
        except ReglaNegocioError as exc:
            return _err(exc, request)
        return Response(AnaliticaService().estado())


class AnaliticaReporteView(APIView):
    def get_permissions(self):
        self.required_permission = PERM_VER
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="analitica_reporte")
    def get(self, request: Request) -> Response:
        try:
            ctx = _ctx(request)
            data = AnaliticaService().obtener_reporte(ctx, sede_raw=_qp(request)[0], desde_raw=_qp(request)[1], hasta_raw=_qp(request)[2])
        except ReglaNegocioError as exc:
            return _err(exc, request)
        if data.get("estado") == "sin_procesar":
            return Response(
                {"estado": "sin_procesar", "mensaje": MSG_SIN_PROCESAR, "reporte": data},
                status=200,
            )
        return Response(data)


class AnaliticaProcesarView(APIView):
    def get_permissions(self):
        self.required_permission = PERM_VER
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="analitica_procesar")
    def post(self, request: Request) -> Response:
        try:
            ctx = _ctx(request)
            body = request.data if isinstance(request.data, dict) else {}
            sede = body.get("sede") or request.query_params.get("sede")
            desde = body.get("desde") or request.query_params.get("desde")
            hasta = body.get("hasta") or request.query_params.get("hasta")
            return Response(
                AnaliticaService().procesar(
                    ctx, sede_raw=str(sede) if sede is not None else None, desde_raw=desde, hasta_raw=hasta
                )
            )
        except ReglaNegocioError as exc:
            if exc.codigo == "CUOTA_PROCESAR":
                exc.mensaje = MSG_CUOTA
            return _err(exc, request)


class AnaliticaLimpiarView(APIView):
    def get_permissions(self):
        self.required_permission = PERM_VER
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="analitica_limpiar_cache")
    def post(self, request: Request) -> Response:
        try:
            ctx = _ctx(request)
            body = request.data if isinstance(request.data, dict) else {}
            sede = body.get("sede") or request.query_params.get("sede")
            desde = body.get("desde") or request.query_params.get("desde")
            hasta = body.get("hasta") or request.query_params.get("hasta")
            todos = str(body.get("todos") or request.query_params.get("todos") or "").lower() in {
                "1",
                "true",
                "yes",
            }
            return Response(
                AnaliticaService().limpiar_cache(
                    ctx,
                    sede_raw=str(sede) if sede is not None else None,
                    desde_raw=desde,
                    hasta_raw=hasta,
                    todos=todos,
                )
            )
        except ReglaNegocioError as exc:
            return _err(exc, request)


class AnaliticaReportePdfView(APIView):
    def get_permissions(self):
        self.required_permission = PERM_PDF
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="analitica_reporte_pdf")
    def get(self, request: Request) -> HttpResponse | Response:
        try:
            ctx = _ctx(request)
            svc = AnaliticaService()
            sede_raw, desde_raw, hasta_raw = _qp(request)
            data = svc.obtener_reporte(
                ctx, sede_raw=sede_raw, desde_raw=desde_raw, hasta_raw=hasta_raw
            )
            if data.get("estado") == "sin_procesar":
                return Response(
                    {"estado": "sin_procesar", "mensaje": MSG_SIN_PROCESAR},
                    status=400,
                )
            pdf = render_pdf_html(data)
            if not pdf or pdf[:4] != b"%PDF":
                logger.warning("PDF analitica sin firma valida; usando respaldo HTML.")
                from apps.m09_analitica.pdf_render import _minimal_pdf_fallback

                meta = data.get("meta") or {}
                filtros = meta.get("filtros") or {}
                titulo = f"Reporte analitica {filtros.get('desde', '')} - {filtros.get('hasta', '')}"
                pdf = _minimal_pdf_fallback(titulo, "Resumen en formato texto (instale xhtml2pdf en el servidor).")
            resp = HttpResponse(pdf, content_type="application/pdf")
            resp["Content-Disposition"] = 'attachment; filename="reporte-analitica.pdf"'
            return resp
        except ReglaNegocioError as exc:
            return _err(exc, request)
        except Exception:
            logger.exception("Fallo al generar PDF de analitica.")
            from apps.m09_analitica.pdf_render import _minimal_pdf_fallback

            pdf = _minimal_pdf_fallback("Reporte analitica", "Error al renderizar. Revise logs del servidor.")
            resp = HttpResponse(pdf, content_type="application/pdf")
            resp["Content-Disposition"] = 'attachment; filename="reporte-analitica.pdf"'
            return resp


class AnaliticaClientesSegmentosView(APIView):
    def get_permissions(self):
        self.required_permission = PERM_VER
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="analitica_clientes_segmentos")
    def get(self, request: Request) -> Response:
        try:
            return Response(AnaliticaService().segmentos_clientes(_ctx(request)))
        except ReglaNegocioError as exc:
            return _err(exc, request)


class AnaliticaClientesTopView(APIView):
    def get_permissions(self):
        self.required_permission = PERM_VER
        return [IsAuthenticated(), HasDynamicPermission()]

    @extend_schema(operation_id="analitica_clientes_top")
    def get(self, request: Request) -> Response:
        try:
            return Response(AnaliticaService().top_clientes(_ctx(request)))
        except ReglaNegocioError as exc:
            return _err(exc, request)
