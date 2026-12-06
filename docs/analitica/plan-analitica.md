# Plan de analítica · MPDW (ejecución 1)

Documento de referencia para la épica 15. Las decisiones D-A1–D-A7 del prompt de ejecución prevalecen sobre este plan.

Ver `docs/development/implementation-report.md` para versión 1.4.2 → 1.4.3.

## Objetivo

Servicio de analítica del panel con paridad ≥90 % demo, fuente OLTP, caché en `analitica_rpt`, sin cálculo en `GET /reporte/`.

## Contrato

`docs/contratos/reporte-analitica.schema.json`

## Desviaciones documentadas

`docs/analitica/paridad.md`