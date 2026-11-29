# ADR-011: Migrar de Talend Open Studio a Python + orquestador

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 1

## Contexto
Qlik retiró Talend Open Studio el 31-ene-2024: no hay parches de seguridad ni versiones nuevas. Si las tablas logísticas se alimentan con jobs de TOS, hay riesgo de seguridad, de que los conectores se rompan y de que el conocimiento quede en una sola persona.

## Opciones consideradas
1. Seguir con TOS: costo cero a corto plazo, pero el riesgo crece cada mes.
2. Qlik Talend Cloud: continuidad visual con soporte, a cambio de una licencia por suscripción.
3. Fork comunitario (Talaxie) o Apache Hop: libres y visuales, con comunidades pequeñas.
4. **Python (pandas/polars) + orquestador** (cron/EventBridge → Prefect/Airflow): sin licencia, versionable, testeable.
5. AWS Glue + Step Functions: escala alta, pero cuesta por DPU y arranca lento.

## Decisión
Opción 4, reutilizando el código de la Fase 2 (`src/etl`: configuración en YAML, cuarentena, idempotencia, tests con moto). La migración se hace job por job (*strangler*), ejecutando el job viejo y el nuevo en paralelo con conciliación de conteos y sumas de `costo_usd` antes de apagar cada job de Talend.

## Consecuencias
El equipo necesita prácticas de ingeniería (PRs, CI, tests). Si el volumen crece a cientos de GB, el mismo diseño pasa a Glue/PySpark sin cambiar el modelo de datos.
