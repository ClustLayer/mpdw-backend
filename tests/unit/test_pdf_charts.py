# Gráficos PDF analítica (HTML/CSS)

from __future__ import annotations

import pytest

from apps.m09_analitica import pdf_charts as pc


@pytest.mark.unit
def test_kv_ignora_valores_invalidos():
    rows = pc._kv([{"etiqueta": "A", "valor": "x"}, {"k": "B", "v": 2}])
    assert rows == [("B", 2.0)]


@pytest.mark.unit
def test_compact_formatos():
    assert "M" in pc._compact(2_500_000)
    assert pc._compact(-1200).startswith("-")


@pytest.mark.unit
def test_css_vbars_y_donut_vacios():
    assert "Sin datos" in pc.css_vbars([], [("V", pc.C_MAGENTA, [1])])
    assert "No hay gastos" in pc.css_donut([])


@pytest.mark.unit
def test_css_change_table_requiere_dos_filas():
    assert "dos periodos" in pc.css_change_table([{"etiqueta": "A"}])
    html = pc.css_change_table(
        [
            {"etiqueta": "Ene", "ventas": 1.0, "gastos": -2.0},
            {"etiqueta": "Feb", "ventas": None, "gastos": 0.5},
        ]
    )
    assert "Feb" in html and "—" in html


@pytest.mark.unit
def test_stat_grid_y_hbars():
    assert pc.stat_grid([]) == ""
    out = pc.css_hbars([("Largo nombre", 10.0), ("B", 0.0)], pc.C_CYAN, limit=1)
    assert "Largo nombre" in out


@pytest.mark.unit
def test_render_arqueo_pdf_genera_bytes():
    from apps.m08_caja.arqueo_pdf import render_arqueo_pdf

    pdf = render_arqueo_pdf(
        {
            "cuadre": {
                "fecha": "2026-12-08",
                "sede": "Principal",
                "estado_jornada": "CERRADO",
                "base_inicial": 0,
                "entrega": 0,
                "ventas_efectivo": 0,
                "adiciones": 20_000,
                "gastos": 30_000,
                "ahorros": 0,
                "transferencias": 0,
                "ventas_transferencia": 0,
                "ventas_tarjeta": 0,
                "cantidad_ventas": 0,
                "efectivo_esperado": -10_000,
            },
            "efectivo_declarado": -10_000,
            "diferencia": 0,
            "observaciones": "ok",
        }
    )
    assert pdf[:4] == b"%PDF"
