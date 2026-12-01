# EVA4 — Avance de cierre técnico

## Primer bloque: operaciones y referencias

- Clasificación de rutas por países: ingreso a Chile (importación), salida de Chile (exportación), otros casos separados.
- Selección y filtrado de rutas en la interfaz, sin cambiar tarifas.
- Instantánea del país de destino y tipo de operación en nuevas cotizaciones.
- Migración aditiva 0015: los registros anteriores se completan únicamente si el catálogo de rutas vigente permite identificar un único país de destino. Si no hay coincidencia inequívoca, permanecen sin clasificación; no se modifican montos, fechas ni identificadores.
- Referencia correlativa: identificador PostgreSQL existente, único y estable (puede tener saltos por secuencias). Búsqueda exacta por número o #número y fechas. Los permisos y filtros se comparten con la exportación CSV.
- Las nuevas columnas de CSV se agregan al final para conservar la posición de las anteriores.

## Pendientes de la entrega integral

- Costos opcionales de flete local y gastos portuarios: validar moneda, importes, cálculo, instantánea, interfaz y CSV.
- Optimización mixta 20/40 pies con pruebas de capacidad, costo y rendimiento.
- Importador Excel con país de destino y compatibilidad histórica.
- Tarifas de rutas inversas: no considerar equivalentes exactos sin validación del cliente.
- Revisar confidencialidad y acceso al repositorio antes de incorporar datos empresariales.
- Evidencia de respaldo y restauración en Neon, regresión, pruebas de aceptación y medición de tiempos; no usar métricas proyectadas como resultados reales.

La herramienta se mantiene interna, sin envíos externos. No imponer las capacidades máximas de un buque como límites de carga de una cotización. Los costos adicionales permanecen pendientes en este bloque.
