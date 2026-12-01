# EVA4 — Avance de cierre técnico

## Primer bloque: operaciones y referencias

- Clasificación de rutas por países: ingreso a Chile (importación), salida de Chile (exportación), otros casos separados.
- Selección y filtrado de rutas en la interfaz, sin cambiar tarifas.
- Instantánea del país de destino y tipo de operación en nuevas cotizaciones.
- Migración aditiva 0015: los registros anteriores se completan únicamente si el catálogo de rutas vigente permite identificar un único país de destino. Si no hay coincidencia inequívoca, permanecen sin clasificación; no se modifican montos, fechas ni identificadores.
- Referencia correlativa: identificador PostgreSQL existente, único y estable (puede tener saltos por secuencias). Búsqueda exacta por número o #número y fechas. Los permisos y filtros se comparten con la exportación CSV.
- Las nuevas columnas de CSV se agregan al final para conservar la posición de las anteriores.

## Segundo bloque: costos opcionales

- Flete local y gastos portuarios habilitados como campos opcionales independientes, en USD/CLP; vacío se envía como cero.
- Se suman una vez al costo logístico (flete marítimo + local + puerto). El valor de mercancía se suma después para el total final.
- Se conservan importe original, moneda y equivalente USD en la cotización (migración aditiva 0016, cero para registros anteriores).
- Se utilizan el mismo tipo de cambio y los valores originales CLP para evitar doble conversión. Desglose y CSV incluyen costos y subtotal logístico.
- Validación del lado servidor y pruebas de suma, persistencia, negativos y falta de tipo de cambio.

## Validación preliminar

- Bloque de operaciones y referencias (commit 80e6a76): checks de frontend y backend aprobados en GitHub Actions.
- Bloque de costos: pendiente confirmar CI sobre el último commit y realizar pruebas de actualización y respaldo antes de integrar.

## Pendientes de la entrega integral

- Optimización mixta 20/40 pies con pruebas de capacidad, costo y rendimiento.
- Importador Excel con país de destino y compatibilidad histórica.
- Tarifas de rutas inversas: no considerar equivalentes exactos sin validación del cliente.
- Revisar confidencialidad y acceso al repositorio antes de incorporar datos empresariales.
- Evidencia de respaldo y restauración en Neon, regresión, pruebas de aceptación y medición de tiempos; no usar métricas proyectadas como resultados reales.

La herramienta se mantiene interna, sin envíos externos. No imponer las capacidades máximas de un buque como límites de carga de una cotización.
