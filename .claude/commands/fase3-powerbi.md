---
description: (Opcional, solo si sobra tiempo) Anexo Power BI equivalente al reporte Jaspersoft.
---
Solo si la Fase 3 en Jaspersoft ya está completa y `/estado` muestra margen de al menos 1 h.
Genera `docs/entrega/anexo_powerbi.md` con:
1. Fuente: Parquet de S3 o la vista `vw_reporte_costos_maritimos` de PostgreSQL.
2. Medidas DAX: `Total Costo USD = SUM(operaciones[costo_usd])`, `Peso Promedio kg = AVERAGE(operaciones[peso_kg])`.
3. Diseño: matriz con filas puerto_origen → estado_actual, segmentador (slicer) de estado limitado a EN TRANSITO y ADUANA; para "pixel-perfect" real, Power BI Report Builder (.rdl) con grupos de tablix y parámetro multivalor.
4. Licenciamiento honesto: Desktop y Report Builder son gratuitos; publicar, compartir y usar la API exportToFile exigen Pro o capacidad Premium/Fabric/Embedded.
5. Pasos para que Sebas lo construya en 30–45 min en Power BI Desktop (Windows), con la captura que debe incluir.
