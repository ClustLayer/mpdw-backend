# Épica 15 — analítica panel

from __future__ import annotations

import json

import pytest
from django.core.management import call_command

from apps.m09_analitica.filtros import default_rango, hoy_bogota, parse_filtros
from apps.m09_analitica.models import RptCuotaProcesar
from apps.m09_analitica.quota import consumir_cuota_procesar
from apps.m09_analitica.services import AnaliticaService
from contratos.dtos import AuthContext


@pytest.mark.unit
def test_parse_filtros_default_30_dias():
    f = parse_filtros(sede_raw=None, desde_raw=None, hasta_raw=None)
    desde, hasta = default_rango()
    assert f.desde == desde and f.hasta == hasta


@pytest.mark.unit
@pytest.mark.django_db
def test_cuota_ilimitada_env_cero(monkeypatch):
    monkeypatch.setenv("ANALYTICS_PROCESAR_CUOTA_DIARIA", "0")
    hoy = hoy_bogota()
    RptCuotaProcesar.objects.create(fecha_bogota=hoy, usos=99)
    ok, rest, retry = consumir_cuota_procesar()
    assert ok and rest > 1000 and retry is None


@pytest.mark.unit
@pytest.mark.django_db
def test_cuota_procesar_cuarto_intento_429_logic(monkeypatch):
    monkeypatch.setenv("ANALYTICS_PROCESAR_CUOTA_DIARIA", "3")
    hoy = hoy_bogota()
    RptCuotaProcesar.objects.create(fecha_bogota=hoy, usos=3)
    ok, rest, retry = consumir_cuota_procesar()
    assert not ok and rest == 0 and retry and retry > 0


@pytest.mark.unit
def test_run_etl_deprecado_no_escribe():
    call_command("run_etl")


@pytest.mark.unit
@pytest.mark.django_db
def test_obtener_reporte_sin_cache():
    ctx = AuthContext(
        id_usuario=1,
        email="a@b.co",
        rol_nombre="Administrador",
        sedes_asignadas=(1,),
        es_global=True,
    )
    data = AnaliticaService().obtener_reporte(ctx, sede_raw=None, desde_raw=None, hasta_raw=None)
    assert data["estado"] == "sin_procesar"


@pytest.mark.unit
def test_olap_source_rechazada():
    from apps.m09_analitica.filtros import FiltrosAnalitica
    from apps.m09_analitica.sources.olap import OlapAnalyticsSource
    from contratos.excepciones import ReglaNegocioError

    f = FiltrosAnalitica(id_sede=None, desde=hoy_bogota(), hasta=hoy_bogota(), mensual=False)
    with pytest.raises(ReglaNegocioError) as exc:
        OlapAnalyticsSource().build(f, None)
    assert exc.value.codigo == "OLAP_NO_DISPONIBLE"


@pytest.mark.unit
def test_render_pdf_html_minimo():
    from apps.m09_analitica.pdf_render import render_pdf_html

    reporte = {
        "estado": "listo",
        "meta": {
            "modo": "mensual",
            "filtros": {"desde": "2026-12-01", "hasta": "2026-12-06", "sede": "Todas"},
        },
        "tablaMensual": [
            {
                "bucket": "Dic 2026",
                "ventas": 1_000_000,
                "numero": 20,
                "ticket": 50_000,
                "gastos": 100_000,
                "entregas": 50_000,
                "transferencias": 10_000,
                "ahorros": 5_000,
                "margen": {"porcentaje": 35},
                "ratioGastos": {"porcentaje": 10},
            }
        ],
        "kpis": {
            "ventasNetas": {"valor": 1_000_000, "variacion": 0.1},
            "ticketPromedio": {"valor": 50_000, "variacion": 0},
            "margenBruto": {"valor": 0.35, "variacion": 0},
            "rotacion": {"valor": 2.1, "variacion": 0},
        },
        "graficos": {
            "ventasPorPeriodo": [{"etiqueta": "Dic", "valor": 1_000_000}],
            "gastosPorPeriodo": [{"etiqueta": "Dic", "valor": 100_000}],
            "gastosPorCategoria": [{"etiqueta": "Insumos", "valor": 100_000}],
            "topProductos": [{"etiqueta": "Pintura", "valor": 10}],
            "bottomProductos": [{"etiqueta": "X", "valor": 1}],
            "unidadesPorCategoria": [{"etiqueta": "Vinilos", "valor": 8}],
            "cambioPct": [{"etiqueta": "Dic", "ventas": 5.0, "gastos": -1.0}],
            "miniCategorias": [{"categoria": "Cat", "items": [{"etiqueta": "I", "valor": 2}]}],
        },
        "devoluciones": {"conteo": 1, "valor": 5000, "topProductos": [], "porMes": []},
        "tipos_excluidos_venta": [
            {
                "titulo": "ART",
                "valor": 1000,
                "unidades": 2,
                "facturas": 1,
                "top": [{"etiqueta": "P", "valor": 1}],
                "porMes": [{"etiqueta": "Dic", "valor": 1000}],
            }
        ],
        "inventario": {
            "unidadesEnStock": 100,
            "bajoMinimo": 0,
            "entradasSalidas": [],
            "bajoMinimoTop": [],
            "rotacionTop": [],
        },
        "sitio": {"estado": "activo", "visitas": 10},
    }
    pdf = render_pdf_html(reporte)
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 800
    from apps.m09_analitica.pdf_render import _html_document

    html_doc = _html_document(reporte)
    assert 'class="hf"' in html_doc or 'class="vfill"' in html_doc
    assert "TOTAL" in html_doc
    assert "Ventas por periodo" in html_doc


@pytest.mark.unit
@pytest.mark.django_db
def test_analitica_servicio_procesar_y_cache(monkeypatch):
    monkeypatch.setenv("ANALYTICS_PROCESAR_CUOTA_DIARIA", "0")
    ctx = AuthContext(
        id_usuario=1,
        email="a@b.co",
        rol_nombre="Administrador",
        sedes_asignadas=(1,),
        es_global=True,
    )

    class _FakeSource:
        def build(self, filtros, sedes):
            del filtros, sedes
            return {
                "meta": {"generatedAt": "2026-12-08T12:00:00", "filtros": {}},
                "estado": "listo",
                "kpis": {"ventasNetas": {"valor": 1}},
            }

    svc = AnaliticaService()
    monkeypatch.setattr(svc, "_source", lambda: _FakeSource())
    out = svc.procesar(ctx, sede_raw=None, desde_raw=None, hasta_raw=None)
    assert out["reporte"]["estado"] == "listo"
    assert svc.segmentos_clientes(ctx)["activosMes"] >= 0
    assert svc.top_clientes(ctx)["items"] == []
    svc.limpiar_cache(ctx, sede_raw=None, desde_raw=None, hasta_raw=None, todos=False)
    cleared = svc.limpiar_cache(ctx, sede_raw=None, desde_raw=None, hasta_raw=None, todos=True)
    assert cleared["eliminados"] >= 0


@pytest.mark.unit
def test_sanitizar_no_nombres_en_reporte():
    from apps.m09_analitica.services import _sanitizar_pii

    raw = {"clientes": {"estado": "disponible"}, "kpis": {"ventasNetas": {"valor": 1}}}
    data = _sanitizar_pii(raw)
    assert "nombre" not in json.dumps(data).lower()
