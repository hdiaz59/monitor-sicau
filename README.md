# Monitor de disponibilidad – SICAU

Revisa **cada 5 minutos, 24/7** el sitio
<https://sicau.pascualbravo.edu.co/SICAU/Account/Login> desde los servidores de
GitHub (no necesita ningún computador encendido) y envía correo a
**hector.diaz@pascualbravo.edu.co** cuando:

| Evento | Correo |
|---|---|
| El sitio se cae | 🔴 ALERTA: SICAU está CAÍDO |
| Sigue caído | 🔴 RECORDATORIO cada 60 min |
| Vuelve a funcionar | 🟢 RESUELTO, con el tiempo total caído |

Se considera **caído** si hay error de conexión, timeout (30 s), certificado SSL
inválido, código HTTP 4xx/5xx, respuesta de más de 15 s, o si la página no
contiene el texto `SICAU`. Para evitar falsas alarmas hace **3 intentos con 20 s
de separación** y solo alerta si los 3 fallan.

## Seguridad

- Las credenciales del correo se guardan como **GitHub Secrets** (cifradas, nunca
  visibles en el código ni en los logs).
- El correo destinatario también es un secreto, así que no queda publicado.
- Solo usa la librería estándar de Python: no se instalan paquetes de terceros.
- El monitor solo hace una petición GET a la página de login; no inicia sesión.

## Instalación (≈10 minutos)

### 1. Crear el repositorio
1. Entre a <https://github.com/new> (cree una cuenta gratis si no tiene).
2. Nombre: `monitor-sicau`. Visibilidad: **Public** (en repos públicos los
   minutos de GitHub Actions son gratis e ilimitados; los secretos siguen
   siendo privados).
3. Suba los archivos de esta carpeta (`monitor.py`, `README.md` y la carpeta
   `.github/workflows/monitor.yml`). Desde la web: *Add file → Upload files*
   y arrastre todo, incluida la carpeta `.github`.

### 2. Crear una contraseña de aplicación para enviar correos
Se recomienda una cuenta Gmail dedicada (ej. `alertas.sicau@gmail.com`):
1. Active la verificación en 2 pasos de esa cuenta.
2. Vaya a <https://myaccount.google.com/apppasswords> y cree una contraseña de
   aplicación llamada "Monitor SICAU". Copie los 16 caracteres.

> Si prefiere usar el correo institucional (Microsoft 365), use
> `SMTP_HOST = smtp.office365.com` y `SMTP_PORT = 587` (requiere que TI tenga
> habilitado SMTP AUTH para esa cuenta).

### 3. Configurar los secretos
En el repositorio: **Settings → Secrets and variables → Actions → New repository secret**

| Nombre | Valor |
|---|---|
| `SMTP_USER` | la cuenta que envía, ej. `alertas.sicau@gmail.com` |
| `SMTP_PASSWORD` | la contraseña de aplicación de 16 caracteres |
| `ALERT_TO` | `hector.diaz@pascualbravo.edu.co` (puede poner varios separados por coma) |
| `SMTP_HOST` | *(opcional)* por defecto `smtp.gmail.com` |
| `SMTP_PORT` | *(opcional)* por defecto `465` |

### 4. Probar
1. Pestaña **Actions** → si aparece un aviso, pulse *I understand… enable them*.
2. Seleccione **Monitor SICAU → Run workflow**, marque **Enviar un correo de
   prueba** y ejecútelo.
3. Verifique que llegó el correo de prueba (revise también *Spam* y marque el
   remitente como seguro).

Listo: desde ahí corre solo cada 5 minutos.

## Uso diario
- **Historial de chequeos:** pestaña *Actions* (cada ejecución muestra el código
  HTTP y el tiempo de respuesta).
- **Estado actual:** archivo `status.json` del repositorio.
- **Pausar el monitor:** *Actions → Monitor SICAU → ⋯ → Disable workflow*.

## Ajustes
Se cambian en `.github/workflows/monitor.yml` (sección `env` del paso *Revisar el sitio*):

| Variable | Defecto | Qué hace |
|---|---|---|
| `REMINDER_MINUTES` | 60 | cada cuánto recordar mientras siga caído |
| `ATTEMPTS` | 3 | intentos antes de declarar caída |
| `TIMEOUT_SECONDS` | 30 | espera máxima por respuesta |
| `SLOW_SECONDS` | 15 | más lento que esto cuenta como falla |
| `EXPECTED_TEXT` | SICAU | texto que debe aparecer en la página |

## Limitaciones a tener en cuenta
- GitHub puede retrasar las ejecuciones programadas unos minutos en horas de
  alta demanda; en la práctica la detección tarda entre 5 y 15 minutos.
- GitHub desactiva los workflows programados tras 60 días sin actividad en el
  repositorio; el workflow hace un commit automático de "heartbeat" para evitarlo.
- Si la universidad bloquea tráfico desde fuera de Colombia o desde centros de
  datos, el monitor podría reportar caídas falsas: en ese caso pida a TI que
  permita las IPs de GitHub Actions.

## Prueba local (opcional)
```powershell
$env:DRY_RUN="1"; $env:PYTHONIOENCODING="utf-8"; python monitor.py
```
Con `DRY_RUN=1` muestra el correo en pantalla en lugar de enviarlo.
