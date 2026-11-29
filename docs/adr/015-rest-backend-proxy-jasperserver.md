# ADR-015: Consumo del reporte vía backend intermedio + REST v2 de JasperReports Server

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 3

## Contexto
Una aplicación web externa debe mostrar o descargar el reporte de forma segura. JasperReports Server expone `rest_v2/reports` (síncrono), `rest_v2/reportExecutions` (asíncrono) y, en la edición comercial, Visualize.js (embebido en JavaScript).

## Opciones consideradas
1. **El navegador llama directo a JasperReports Server:** obliga a exponer el servidor a Internet y a poner credenciales o tokens en el navegador, y cualquier usuario podría mandar el filtro que quisiera. Queda descartada.
2. **Backend propio como intermediario:** la app autentica al usuario (OIDC/JWT), valida `EstadoFiltro` contra una lista blanca y llama a Jasper por HTTPS con un **usuario de servicio** de solo ejecución, cuya clave está en un gestor de secretos. Jasper queda en una red privada.
3. **Visualize.js con SSO por token pre-autenticado:** ofrece reporte interactivo embebido sin manejar usuario/clave, pero requiere edición comercial, CORS y configuración de autenticación externa.

## Decisión
Opción 2 como patrón principal: `GET /rest_v2/reports/<ruta>.pdf` para reportes livianos y `reportExecutions` asíncrono con *polling* para los pesados. La opción 3 queda como alternativa si negocio necesita interactividad embebida.

## Consecuencias
- Las credenciales nunca salen del backend. El backend aplica autorización, lista blanca, límites de tasa, *timeouts*, caché y auditoría (quién pidió qué y con qué filtro).
- El backend pasa a ser una pieza más que operar, pero es el mismo backend que ya tiene la aplicación.
- El usuario de servicio solo tiene permiso de ejecución sobre `/reports/logistica` y su data source lee únicamente la vista (`rol_reporte_lectura`, ADR-012).
