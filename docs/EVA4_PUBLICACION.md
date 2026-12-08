# Publicación EVA4 — lista de control

## Candidato y alcance

- Rama de entrega: `eva4/entrega-definitiva`.
- Base funcional validada: `413a58a`, 355 pruebas aprobadas y cobertura reportada del 92% en CI.
- Los entornos locales con usuarios `*_eva4` y tarifas sintéticas no se transfieren a producción.
- El entorno de producción debe conservar su DATABASE_URL, usuarios, datos maestros y cotizaciones.
- Las rutas oficiales hacia Callao se incorporan mediante `incorporar_rutas_callao` sin sobrescribir las tarifas existentes. Las tarifas de retorno requieren confirmación comercial independiente.

## Antes de publicar

- [ ] Verificar en Render el repositorio, rama y commit desplegado de API y frontend, los comandos de build y el modo de auto-deploy.
- [ ] Revisar diferencias de la rama desplegada con el candidato; no forzar el historial ni asumir que render-production es equivalente a main.
- [ ] Confirmar que la base externa existente es la que debe conservarse, sin divulgar su URL ni credenciales.
- [ ] Obtener respaldo consistente de producción y comprobar su restauración en una base separada autorizada. No incluir respaldos en Git.
- [ ] Ensayar migraciones 0015–0017 sobre la copia; comparar conteos y valores de cotizaciones antes y después, verificar detalles históricos.
- [ ] Aprobar CI del candidato exacto, revisión visual y pruebas de aceptación.
- [ ] Coordinar una ventana sin nuevas cotizaciones durante la actualización de esquema. Confirmar que BOOTSTRAP_RESET_ADMIN_PASSWORD no esté activo.

## Publicación

1. Integrar cambios a la rama de publicación mediante una integración revisada, sin force-push.
2. Publicar primero la API, comprobando que build.sh y migrate concluyan, y que /health/ responda correctamente.
3. Publicar el frontend una vez disponible la API compatible. El frontend EVA4 envía incluir_mixta y requiere la versión nueva del backend.
4. Verificar login, permisos, rutas de ambos sentidos, costos opcionales, cotizaciones, historial y CSV. No crear operaciones sintéticas en producción sin autorización.
5. Registrar los commits y despliegues exactos, resultados, y evidencias sin datos confidenciales.

## Recuperación

No ejecutar migrate hacia 0014 como mecanismo de rollback rutinario: perdería los campos nuevos y la composición de contenedores mixtos. La migración 0017 incluye una protección frente a esa pérdida. Incluso un rollback de código a una versión que desconoce MX puede mostrar datos de forma incorrecta.

Si falla la publicación, detener nuevas escrituras, evaluar el estado del esquema y de los datos, y priorizar una corrección hacia adelante compatible. Cualquier restauración del respaldo o reversión de esquema requiere autorización y reconciliación de las escrituras posteriores al respaldo. No sobrescribir la base de producción sin un plan aprobado.
