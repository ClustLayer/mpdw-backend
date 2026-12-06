# QA Épica 15 — Analítica panel

- [ ] `GET /api/v1/analitica/reporte/` sin caché → `sin_procesar`
- [ ] `POST /api/v1/analitica/procesar/` cuota 3/día Bogotá, 4.º → 429 + Retry-After
- [ ] Permisos empleado 403; admin/gerente OK
- [ ] Sin PII en JSON/PDF
- [ ] `run_etl` deprecado
- [ ] Marketing autorizar/revocar API
- [ ] Frontend `/panel/analitica` + tracking off por defecto