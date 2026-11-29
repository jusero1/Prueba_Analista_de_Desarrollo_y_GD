# ADR-017: Hotfix Buenaventura→Tumaco: flag activado por entorno + script SQL auditado

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 4

## Contexto
El negocio pide redirigir a Tumaco, en menos de 24 h, las cargas con destino Buenaventura, con un recargo del 12 % en `costo_usd`. La regla ya existe en el código (ADR-004) detrás del flag `bloqueo_buenaventura_2026.activa`, que viene apagado. El hotfix tiene que llegar a dos lugares: la ETL (Parquet en S3) y la base PostgreSQL de la que lee el reporte Jasper.

Restricción encontrada: el golden test `test_pipeline_end_to_end` exige `redirigidos == 0` con el YAML versionado ("la regla viene desactivada por defecto"). Se probó a poner `activa: true` en `config/pipeline.yaml` y falla (`assert 2 == 0`). Los tests son la especificación y no se tocan.

## Opciones consideradas
1. **`activa: true` en el YAML versionado:** es el cambio más visible, pero rompe un golden test y deja el comportamiento de emergencia como valor por defecto de todos los entornos (dev, CI, pruebas).
2. **`if puerto == "BUENAVENTURA"` en el código:** es rápido, pero mezcla negocio con código, no deja auditoría y para revertirlo hay que hacer otro despliegue.
3. **Flag apagado en el YAML y activado en la ejecución de producción (`etl-aws --hotfix`), más `sql/06_hotfix_tumaco.sql`** para la base del reporte, con tabla de auditoría y su reversión `sql/07`.

## Decisión
Opción 3. El YAML versionado conserva el valor seguro por defecto y los tests cubren los dos estados del flag (`test_regla_inactiva_no_cambia_datos` y `test_pipeline_con_hotfix_activo`). El cambio de código se limita a que `tareas.py etl-aws` reenvíe `--hotfix`, cosa que antes no hacía: sin ese cambio, la regla no se podía activar en producción. En la base de datos, la regla se aplica en una sola transacción. Antes de modificar cada fila se guardan el puerto y el costo originales en `ajuste_regla_negocio`, que es append-only. Un índice único parcial impide que haya dos ajustes vigentes de la regla para la misma operación (idempotencia), y un bloque de controles aborta la transacción si el impacto no es exactamente el analizado: 2 operaciones, 0 entregadas, 0 descuadres.

## Consecuencias
- Resultado verificado: OP-2026-002 2100.00→2352.00 y OP-2026-004 1650.00→1848.00. OP-2026-001 (ENTREGADO) no cambia y OP-2026-006 (cuarentena) no entra en el cálculo.
- La reversión no recalcula dividiendo entre 1.12: restaura los valores originales auditados, así que el centavo es exacto. Se probó el ciclo aplicar → re-aplicar (0 filas) → revertir → re-aplicar.
- Deuda técnica: la activación vive en el comando que ejecuta producción y no en un archivo de configuración versionado por entorno. Con un orquestador real (Airflow, Step Functions), el flag iría en la configuración del entorno (Parameter Store o un overlay `config/produccion.yaml`), con su propio PR.
- `--hotfix` activa **todas** las redirecciones configuradas. Hoy solo hay una. Si hubiera varias, haría falta activarlas por nombre (`--regla bloqueo_buenaventura_2026`).
- `historial_estado` no se usa porque una redirección no es un cambio de estado. Mezclarla ahí rompería el significado de la tabla.
