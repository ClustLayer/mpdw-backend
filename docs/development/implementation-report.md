# Informe de implementación — Épica 15 Analítica (ejecución 1/2)

| Campo | Valor |
| --- | --- |
| Rama | `feature/epic-15-analytics` |
| Versión base verificada | **1.4.2** (`pyproject.toml`, `CHANGELOG.md`, entrada Sprint 4 Épica 13 + 21) |
| Versión objetivo | **1.4.3** |
| Evidencia versión | `develop` actualizado (`ab5eb03` backend); sin etiqueta git SemVer en remoto; fuentes de paquete y changelog coinciden en 1.4.2 |
| Complejidad | CRITICAL |
| Dominio | full-stack |

## goal

Cerrar el servicio de analítica del panel con ≥90 % paridad frente a la demo, OLTP activo, caché + cuota Procesar, sin ETL en petición GET, sin PII en respuestas.

## scope

- Backend `m09_analitica`: contrato JSON, OLTP source, OLAP stub, caché `analitica_rpt`, endpoints, PDF WeasyPrint, consentimiento marketing (P-01), `run_etl` deprecado.
- Frontend: `/panel/analitica`, componentes demo, flags tracking D-A6.

## out of scope

- mpdw-analytics, Power BI, margen kardex (pendiente_etl), caja/K1-K4 cifras (pendiente_modulo), nombres de clientes en panel.

## requirements

| ID | Etiqueta | Nota |
| --- | --- | --- |
| D-A1 | CONFIRMED | `ANALYTICS_SOURCE=oltp` default |
| D-A2 | CONFIRMED | Procesar solo caché, cuota 3/día Bogotá |
| D-A3 | CONFIRMED | Margen `pendiente_etl` |
| D-A5 | CONFIRMED | Default 30 días + comparación 30 anteriores |
| D-A6 | CONFIRMED | Tracking promo off, sitio `bloqueado` |
| P-01 | CONFIRMED | Modelo autorización marketing |
| HU_S4_03 usuario en eventos | CONFIRMED contradicción | Backend puede persistir `id_usuario` en ingestión existente; **esta épica no envía usuario desde FE** |

## acceptance criteria

Ver prompt épica 15 (16 criterios); cubiertos por pruebas en `tests/unit/test_epic15_analitica*.py`, Playwright `epic-15-analytics.spec.ts`.

## specialists

- Backend + query performance: consultas agregadas OLTP.
- Frontend + accessibility: gráficos SVG y WCAG.
- Security: sin PII, permisos y alcance sede.
- No data-engineering ETL (ejecución 2).

## quality gates

`make calidad` backend; `pnpm run calidad` frontend (G-00 pipeline).

## documents to update

`docs/analitica/*`, `docs/qa/epic-15.md`, `docs/qa/epic-15-paridad.md`, `CHANGELOG.md`, OpenAPI, `docs/vexarq/status.html` si aplica.

## open questions

- Texto jurídico autorización marketing: `PENDIENTE_APROBACION_JURIDICA`.