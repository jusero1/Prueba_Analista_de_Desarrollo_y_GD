# ADR-014: JRXML en formato JasperReports 6.x

- **Estado:** aceptada (pendiente de confirmar la versión del servidor del evaluador)
- **Fecha:** 2026-11-29
- **Fase:** 3

## Contexto
JasperReports 7 cambió el formato del JRXML: dejó el esquema XSD clásico `http://jasperreports.sourceforge.net/jasperreports` y pasó a elementos genéricos como `<element kind="textField">`. Un archivo en formato 7 no compila en una librería 6.x. Jaspersoft Studio 7 convierte los archivos 6.x al abrirlos, y después de guardarlos ya no sirven en 6.x.

## Opciones consideradas
1. **Formato 6.x (XSD clásico):** lo leen JasperReports Server y Studio 6.x, que son los más extendidos en las empresas, y Studio 7 lo puede importar. El validador del repositorio usa la librería 6.21.3.
2. **Formato 7:** es el futuro de la herramienta, pero no abre en servidores 6.x/8.x con librería 6. Si el evaluador usa 6.x, el reporte "no compila".

## Decisión
Formato 6.x. Se usa `textAdjust="StretchHeight"` (la forma vigente en 6.x reciente) en lugar del atributo obsoleto `isStretchWithOverflow`, para no generar advertencias al compilar con 6.21.

## Consecuencias
- Compila con `python tareas.py jrxml` (JasperReports 6.21.3).
- Si el evaluador usa Studio 7: debe abrir el archivo y dejar que Studio lo convierta, o fijar la compatibilidad 6.x en *Preferences → Jaspersoft Studio → Compatibility*. Para validar con 7 hay que cambiar `jasperreports.version` en `scripts/validar_jrxml/pom.xml`.
- `textAdjust` no existe en versiones 6.x antiguas (anteriores a 6.10 aprox.). Si el servidor fuera tan viejo, se vuelve a `isStretchWithOverflow="true"`.
