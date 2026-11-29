# ADR-012: Fuente del reporte Jasper = vista en PostgreSQL

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 3

## Contexto
El reporte "Indicadores de Costos de Operación Marítima" necesita, por operación: puerto de origen (nombre), estado actual (MAYÚSCULAS), costo y peso. El modelo 3NF de la Fase 1 reparte esos datos en `operacion`, `puerto`, `estado_operacion`, `tipo_carga` y `transportista`. La Fase 2 deja además los datos curados en Parquet en S3.

## Opciones consideradas
1. **Consulta con todos los JOIN dentro del JRXML:** no requiere objetos en la BD, pero acopla el reporte al modelo físico; cada cambio de tabla obliga a editar y volver a publicar el JRXML. El data source necesitaría permiso de lectura sobre todas las tablas.
2. **Vista `vw_reporte_costos_maritimos` en PostgreSQL:** un contrato estable con alias iguales a los `$F{}`. Se le puede dar permiso de lectura solo a esta vista (`rol_reporte_lectura`) y se puede probar con `psql`.
3. **Athena (JDBC) sobre el Parquet de S3:** sirve para histórico grande y desacopla el reporte de la BD transaccional, pero agrega latencia y costo por consulta, y además hay que instalar el driver en JasperReports Server. Para 5 filas no compensa.
4. **Vista materializada:** sirve cuando hay mucho volumen y se agrega con frecuencia, pero exige una política de `REFRESH` y los datos pueden quedar desactualizados. No se necesita con este volumen.

## Decisión
Opción 2. El JRXML solo hace `SELECT … FROM vw_reporte_costos_maritimos WHERE $X{IN,…} ORDER BY …`, y el agrupamiento y los totales se calculan en Jasper. La vista no filtra ni ordena: de eso se encarga el reporte.

## Consecuencias
- Un cambio en el modelo se absorbe en la vista con `CREATE OR REPLACE VIEW`, sin tocar el JRXML (mientras no cambien los nombres ni los tipos de las columnas).
- Mínimo privilegio: el usuario del data source solo lee la vista.
- Si el volumen crece, primero se crea un índice en `operacion (id_estado_actual, puerto_origen)` (Fase 2). Después vendría una vista materializada y, para histórico frío, Athena sobre S3.
