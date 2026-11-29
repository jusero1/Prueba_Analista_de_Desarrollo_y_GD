# Carga real a Amazon S3 sin licencias comerciales

AWS no vende licencias: se paga por uso. Una cuenta nueva entra al **Free plan** con USD 100 en créditos (hasta 200 completando actividades), válido 6 meses o hasta agotar créditos. Esta prueba mueve kilobytes: el costo real es de centavos y lo cubren los créditos. AWS puede pedir una tarjeta para verificar la identidad.

> Haz el paso 1 **primero**: la activación de una cuenta nueva a veces tarda. Mientras tanto avanza con la Fase 2 usando `moto`.

## 1. Cuenta y seguridad mínima (20 min, en la consola web)
1. Crear la cuenta en aws.amazon.com/free → elegir **Free plan**.
2. Usuario raíz: activar **MFA**. No usar el root para nada más.
3. **Billing → Budgets**: presupuesto de USD 1 con alerta por correo al 80 %.
4. Identidad administrativa para preparar el bucket. **Recomendado:** IAM Identity Center → usuario con permiso `AdministratorAccess` y `aws configure sso --profile admin-prueba` (credenciales temporales). Alternativa rápida: IAM user `admin-prueba` con access key, que desactivas al terminar.
5. Crear un segundo usuario `etl-logistica` **sin consola**, con la política de mínimo privilegio que genera el script del paso 2 (`infra/aws/politica_iam_etl.generada.json`). Este es el que usa el pipeline.

## 2. CLI y bucket (10 min)
```powershell
aws --version          # instalar AWS CLI v2 para Windows (MSI) si falta
aws configure --profile admin-prueba           # access key del usuario admin
aws configure --profile etl-logistica          # access key del usuario del ETL
python tareas.py aws-preparar --bucket roldan-prueba-logistica-<sufijo> --perfil admin-prueba
```
El script crea el bucket con bloqueo de acceso público, ACL deshabilitadas, cifrado SSE-S3, versionado, política que rechaza conexiones sin TLS, ciclo de vida (la cuarentena expira a 90 días) y etiquetas de gobierno. Más controles en `docs/seguridad.md`. Los nombres de bucket son globales: usa un sufijo único.

## 3. Ejecutar el pipeline real
```powershell
# .env ya existe tras 'python tareas.py setup': completa AWS_PROFILE=etl-logistica, AWS_REGION, S3_BUCKET
python tareas.py etl-aws
python tareas.py aws-verificar      # lista objetos y relee el Parquet desde S3
```

## 4. Evidencia para el PDF
- Salida de `python tareas.py etl-aws` y `python tareas.py aws-verificar` (conteos 6/5/1, llaves S3).
- Captura de la consola S3 mostrando `curated/operaciones/anio_arribo=2026/mes_arribo=8/` y `quarantine/`.
- Captura de la pestaña *Properties* (cifrado, versionado) y *Permissions* (bloqueo público).
- Opcional (+puntos, centavos de costo): consulta en **Athena** sobre el Parquet (`CREATE EXTERNAL TABLE … PARTITIONED BY (anio_arribo int, mes_arribo int) STORED AS PARQUET` + `MSCK REPAIR TABLE`), con resultado de la suma de `costo_usd` por `puerto_origen`.

## 5. Nunca
- Llaves en el código, en `config/`, en capturas o en el repo (`.env` está en `.gitignore`).
- Bucket público.
- Usar el usuario root para ejecutar el pipeline.

Después de la evaluación: vaciar y borrar el bucket, y desactivar las access keys.
