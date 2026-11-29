# Seguridad del proyecto (repositorio público)

Principio rector: **un repositorio público debe poder clonarse por cualquiera sin exponer nada**. Nada sensible vive en el código; todo acceso se da con identidades de mínimo privilegio y credenciales de corta duración.

## 1. Repositorio GitHub — configuración manual (10 min, una vez)
En *Settings* del repositorio:
| Dónde | Qué activar | Por qué |
|---|---|---|
| Cuenta → Password and authentication | **2FA** | Proteger la cuenta dueña del repo |
| Code security | **Secret scanning** + **Push protection** | GitHub bloquea el push si detecta una llave |
| Code security | **Dependabot alerts** y **security updates** | Avisos de CVE en dependencias |
| Code security | **CodeQL default setup** (Python) | Análisis estático de seguridad |
| Code security | **Private vulnerability reporting** | Canal privado (ver SECURITY.md) |
| Rules → Rulesets → `main` | Require PR · Require status checks (`calidad-python`, `secretos`, `reporte-jrxml`) · Block force pushes · Restrict deletions · Linear history | Nada llega a producción sin CI en verde |
| Actions → General | Workflow permissions: **Read repository contents** | El `GITHUB_TOKEN` no puede escribir |

> Siendo un único desarrollador no puedes aprobar tu propio PR: exige PR + checks, pero no aprobaciones (o 0 aprobaciones). Explícalo así en la Fase 4.

## 2. Qué NO se publica
- `.env`, `infra/aws/*.generada.json`, `*.jasper`, `target/` → en `.gitignore`.
- `docs/enunciado.md` (el texto de la prueba es material de la empresa) → en `.gitignore`; en el repo se describen los requisitos con palabras propias.
- Datos: el CSV es de ejemplo (empresas y contactos ficticios de la prueba). En un caso real, `contacto_transportista` sería un dato personal (Ley 1581 de 2012 en Colombia) → se enmascara o se excluye de la capa pública.

## 3. Defensa en capas contra fugas de secretos
1. **Pre-commit** (`gitleaks`, `detect-private-key`, `detect-aws-credentials`): bloquea el commit en tu equipo.
2. **CI** (`gitleaks-action`): revisa todo el historial en cada push/PR. Gratis en cuentas personales; en organizaciones requiere licencia.
3. **Push protection** de GitHub: última barrera en el servidor.
4. `python tareas.py seguridad`: escaneo manual antes de publicar.

Si alguna vez se filtra una llave: **revocarla primero** (IAM → desactivar access key), después limpiar el historial. Borrar el commit no basta.

## 4. AWS
- **Root**: solo con MFA y solo para facturación. Presupuesto con alerta (USD 1).
- **Humanos**: IAM Identity Center + `aws configure sso` → credenciales temporales (horas), sin llaves permanentes en disco. Alternativa aceptable para la prueba: usuario IAM con access key en el perfil local `~/.aws/credentials`, nunca en el repo.
- **Pipeline**: identidad `etl-logistica` con política de mínimo privilegio (`infra/aws/politica_iam_etl.json`): solo `PutObject`/`GetObject` en los prefijos `curated/operaciones` y `quarantine/operaciones`, y `ListBucket` acotado a esos prefijos. No puede borrar ni tocar otros buckets.
- **Bucket** (`scripts/aws_preparar.py`): bloqueo público total, ACL deshabilitadas, cifrado SSE-S3, versionado (recuperar sobrescrituras), política que **rechaza conexiones sin TLS**, ciclo de vida y etiquetas de gobierno.
- **CI/CD hacia AWS** (si se automatiza el despliegue): **OIDC** entre GitHub Actions y un rol IAM (`infra/aws/oidc_github_trust_policy.json`), restringido a este repo y a la rama `main`. Cero secretos guardados en GitHub.
- **Auditoría**: CloudTrail *Event history* registra las llamadas a la API (90 días, sin costo).
- Al terminar la evaluación: vaciar y borrar el bucket, desactivar las access keys.

## 5. REST API de JasperReports Server (Fase 3)
Arquitectura: `Navegador → App web (backend) → JasperReports Server`, nunca navegador → Jasper directo.
- **Credenciales**: usuario de servicio en Jasper con rol de **solo ejecución** sobre la carpeta `/reports/logistica`; su secreto en un gestor (AWS Secrets Manager / SSM Parameter Store), no en el código ni en el frontend.
- **Transporte**: HTTPS/TLS 1.2+ extremo a extremo; Jasper en red privada, expuesto solo al backend (security group / firewall).
- **Autenticación del usuario final**: el backend valida su sesión (OIDC/JWT) y solo entonces llama a Jasper. Si se embebe con Visualize.js: SSO por token pre-autenticado de vida corta, no usuario/clave.
- **Entrada**: `EstadoFiltro` se valida contra una **lista blanca** (`EN TRANSITO`, `ADUANA`) en el backend. En el JRXML se usa `$X{IN, …}` (consulta parametrizada) y **nunca** `$P!{…}` (sustitución literal → inyección SQL). El validador de JRXML lo falla automáticamente.
- **Base de datos**: el data source de Jasper usa un usuario de PostgreSQL de **solo lectura** sobre la vista del reporte.
- **Operación**: límites de tasa y tiempo en el backend, ejecución asíncrona (`rest_v2/reportExecutions`) para reportes pesados, CORS restringido al dominio de la app, auditoría de quién ejecutó qué reporte y con qué filtro.

## 6. Entorno local
- PostgreSQL de Docker publicado solo en `127.0.0.1` y con clave aleatoria tomada de `.env`.
- Claude Code (`.claude/settings.json`): no puede leer `.env`, no puede editar `tests/` ni `data/raw/`, y debe pedir confirmación para `git push`, comandos `aws` y la carga real.
