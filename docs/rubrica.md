# Rúbrica de autoevaluación (la usa el agente `evaluador-tecnico`)

Escala por criterio: 0 = ausente · 1 = superficial · 2 = correcto · 3 = sobresaliente (correcto + justificado + verificado).

## Fase 1 (20%)
- [ ] Diagrama ER legible (Mermaid/dbdiagram) con PK, FK y cardinalidades
- [ ] Explica 1NF→2NF→3NF con ejemplos tomados del CSV (dependencia transitiva transportista)
- [ ] DDL ejecutable con PK/FK/CHECK/NOT NULL y tipos correctos (`NUMERIC` para dinero)
- [ ] ACID: transacción concreta, qué pasa si falla el 2.º paso, aislamiento/bloqueos, WAL
- [ ] Menciona límite de ACID con sistemas externos (outbox/saga)
- [ ] Talend: riesgo por retiro de TOS + recomendaciones + alternativa en código con comparación

## Fase 2 (30%)
- [ ] Script ejecutable end-to-end, modular, con logging y configuración externa
- [ ] Limpieza: nulos ("NULL" texto), mayúsculas, trim, tipos, duplicados
- [ ] Validación de rangos y tratamiento de la inconsistencia "calificaciones 0–100" explícito
- [ ] Cuarentena de registros inválidos con motivo
- [ ] Carga a S3 en Parquet (compresión, particiones), sin credenciales en código
- [ ] Tests automatizados (moto) en verde
- [ ] Optimización SQL: diagnóstico con EXPLAIN, índices adecuados, particionado, sargabilidad, mantenimiento

## Fase 3 (25%)
- [ ] JRXML compila
- [ ] Grupos puerto_origen → estado_actual con ORDER BY coherente
- [ ] `$V{TOTAL_COSTO}` (suma por puerto) y promedio de peso con resetType correcto
- [ ] `$P{EstadoFiltro}` funcional con `$X{IN}` o equivalente y valores restringidos
- [ ] Diseño gerencial (título, fecha, totales generales, formato moneda, paginación)
- [ ] REST API: autenticación, usuario de servicio, backend intermedio, HTTPS, async/Visualize.js

## Fase 4 (25%)
- [ ] Estrategia de ramas clara y justificada frente a alternativas (GitFlow vs trunk-based)
- [ ] Protección de ramas + CI + revisiones en PR
- [ ] Comandos git del hotfix completos, incluido back-merge a develop y tag
- [ ] Regla de redirección configurable, auditada, idempotente, excluye ENTREGADO
- [ ] Scrum: análisis de impacto, roles correctos (PO/Dev/SM), opciones de negociación, preguntas al negocio

## Transversal
- [ ] Supuestos declarados explícitamente
- [ ] README que permite reproducir todo en < 10 min
- [ ] Redacción breve, profesional y en español
