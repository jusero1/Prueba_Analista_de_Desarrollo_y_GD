# ADR-010: Cambio de estado y trazabilidad en una sola transacción (trigger como red de seguridad)

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 1

## Contexto
Cambiar el estado de una operación y registrar el evento en `historial_estado` debe ocurrir "todo o nada". Hay usuarios concurrentes y, a futuro, pasos externos (S3, notificaciones).

## Opciones consideradas
1. **Transacción explícita** `BEGIN; SELECT … FOR UPDATE; UPDATE; INSERT; COMMIT;`: visible, fácil de probar y la aplicación aporta el usuario y el motivo. A cambio, depende de que cada desarrollador la use.
2. **Trigger `AFTER UPDATE`** que inserta el evento: imposible de olvidar, pero la lógica queda oculta y el trigger no conoce el motivo ni el usuario de la aplicación.
3. `SERIALIZABLE` sin bloqueo explícito: correcto, pero exige reintentos ante el error 40001.
4. Para pasos externos: 2PC (bloqueante, deshabilitado por defecto) frente a **Outbox/Saga**.

## Decisión
Opción 1 como camino principal, con `READ COMMITTED` + `FOR UPDATE` + la condición sobre el estado previo (evita la actualización perdida). Se recomienda el trigger (opción 2) como red de seguridad cuando haya varios escritores. Para sistemas externos: Transactional Outbox o Saga con compensación, nunca 2PC.

## Consecuencias
`sql/03_demo_acid.sql` demuestra el COMMIT, el ROLLBACK ante un fallo en el 2.º paso, el aislamiento con una segunda sesión real (`dblink`) y el trigger (creado y revertido, porque el DDL es transaccional). Un hecho confirmado no se borra: se compensa con otro evento trazado.
