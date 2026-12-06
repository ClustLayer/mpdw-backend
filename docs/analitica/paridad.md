# Paridad demo ↔ MPDW (épica 15, ejecución 1)

| Ítem | Estado | Notas |
| --- | --- | --- |
| Filtros sede/fechas/atajos | OK | Default 30 días (D-A5) |
| Banner procesar + cuota | OK | POST `/procesar/`, 3/día |
| 9 KPIs | Parcial | Margen `pendiente_etl` (D-A3); gastos/entregas `pendiente_modulo` |
| Tabla mensual | Parcial | Sin columnas de caja hasta M08 |
| Ventas / productos / artísticos / inventario / devoluciones | OK OLTP | Dataset depende de datos sede |
| Sitio web | Bloqueado | D-A6 / D-02 |
| PDF | Parcial | WeasyPrint si disponible; HTML fallback |
| Gráficos SVG demo | Parcial | KPI + secciones clave; port completo en iteración UI |

Desviaciones vinculantes: margen kardex (ejecución 2), caja K1-K4, nombres de clientes (ejecución 2 + P-01).