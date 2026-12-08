"""
Monitor de disponibilidad para SICAU (Pascual Bravo).

- Revisa la URL varias veces para evitar falsas alarmas.
- Considera "caído" si: error de conexión, timeout, código HTTP >= 400,
  o si la página no contiene el texto esperado.
- Envía correo SOLO cuando cambia el estado (cae / se recupera) y un
  recordatorio cada REMINDER_MINUTES mientras siga caído.
- Guarda el estado en status.json para recordar entre ejecuciones.

Usa solo la librería estándar de Python. Configuración por variables de entorno.
"""
import json
import os
import smtplib
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

URL = (os.environ.get("MONITOR_URL") or "https://sicau.pascualbravo.edu.co/SICAU/Account/Login")
EXPECTED_TEXT = (os.environ.get("EXPECTED_TEXT") or "SICAU")
TIMEOUT = int((os.environ.get("TIMEOUT_SECONDS") or "30"))
ATTEMPTS = int((os.environ.get("ATTEMPTS") or "3"))
RETRY_WAIT = int((os.environ.get("RETRY_WAIT_SECONDS") or "20"))
SLOW_SECONDS = float((os.environ.get("SLOW_SECONDS") or "15"))
REMINDER_MINUTES = int((os.environ.get("REMINDER_MINUTES") or "60"))
STATE_FILE = (os.environ.get("STATE_FILE") or "status.json")
DRY_RUN = (os.environ.get("DRY_RUN") or "") == "1"

SMTP_HOST = (os.environ.get("SMTP_HOST") or "smtp.gmail.com")
SMTP_PORT = int((os.environ.get("SMTP_PORT") or "465"))
SMTP_USER = (os.environ.get("SMTP_USER") or "").strip()
SMTP_PASSWORD = (os.environ.get("SMTP_PASSWORD") or "").strip()
if "gmail" in SMTP_HOST:
    SMTP_PASSWORD = SMTP_PASSWORD.replace(" ", "")  # claves de aplicación de Gmail
ALERT_TO = (os.environ.get("ALERT_TO") or "hector.diaz@pascualbravo.edu.co").strip()
ALERT_FROM = (os.environ.get("ALERT_FROM") or SMTP_USER)

COL = timezone(timedelta(hours=-5))  # Hora de Colombia


def now():
    return datetime.now(COL)


def check_once():
    """Devuelve (ok, detalle, segundos)."""
    req = urllib.request.Request(URL, headers={"User-Agent": "UptimeMonitor/1.0"})
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ssl.create_default_context()) as resp:
            body = resp.read(500_000).decode("utf-8", errors="replace")
            elapsed = time.monotonic() - start
            if EXPECTED_TEXT and EXPECTED_TEXT.lower() not in body.lower():
                return False, f"HTTP {resp.status}, pero la página no contiene '{EXPECTED_TEXT}'", elapsed
            if elapsed > SLOW_SECONDS:
                return False, f"HTTP {resp.status}, respuesta muy lenta ({elapsed:.1f}s)", elapsed
            return True, f"HTTP {resp.status} en {elapsed:.2f}s", elapsed
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code} {e.reason}", time.monotonic() - start
    except urllib.error.URLError as e:
        return False, f"Error de conexión: {e.reason}", time.monotonic() - start
    except ssl.SSLError as e:
        return False, f"Error de certificado SSL: {e}", time.monotonic() - start
    except TimeoutError:
        return False, f"Sin respuesta en {TIMEOUT}s (timeout)", time.monotonic() - start
    except Exception as e:  # noqa: BLE001
        return False, f"Error inesperado: {type(e).__name__}: {e}", time.monotonic() - start


def check():
    """Varios intentos: está caído solo si TODOS fallan."""
    details = []
    for i in range(1, ATTEMPTS + 1):
        ok, detail, _ = check_once()
        print(f"[{now():%Y-%m-%d %H:%M:%S}] Intento {i}/{ATTEMPTS}: {'OK' if ok else 'FALLA'} - {detail}")
        if ok:
            return True, detail
        details.append(detail)
        if i < ATTEMPTS:
            time.sleep(RETRY_WAIT)
    return False, details[-1]


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"status": "up"}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
        f.write("\n")


def _smtp_send(msg, port):
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(SMTP_HOST, port, context=ctx, timeout=30) as s:
            s.login(SMTP_USER, SMTP_PASSWORD)
            s.send_message(msg)
    else:
        with smtplib.SMTP(SMTP_HOST, port, timeout=30) as s:
            s.starttls(context=ctx)
            s.login(SMTP_USER, SMTP_PASSWORD)
            s.send_message(msg)


def diagnose():
    """Pistas para corregir las credenciales SIN revelar sus valores."""
    domain = SMTP_USER.rsplit("@", 1)[-1] if "@" in SMTP_USER else "(sin @: no es un correo completo)"
    pw = SMTP_PASSWORD
    app_pw = len(pw) == 16 and pw.isalpha() and pw.islower()
    print("---- Diagnóstico (valores ocultos) ----", file=sys.stderr)
    print(f"Servidor: {SMTP_HOST} | Dominio de SMTP_USER: {domain}", file=sys.stderr)
    print(f"Longitud de SMTP_PASSWORD: {len(pw)} | ¿formato de clave de aplicación Gmail?: {app_pw}", file=sys.stderr)
    if "gmail" in SMTP_HOST:
        if domain not in ("gmail.com", "googlemail.com"):
            print("PISTA: smtp.gmail.com solo acepta cuentas @gmail.com (o Google Workspace con SMTP habilitado).", file=sys.stderr)
        if not app_pw:
            print("PISTA: la clave de aplicación de Gmail son 16 letras minúsculas; esta no lo es "
                  "(probablemente es la contraseña normal).", file=sys.stderr)
        else:
            print("PISTA: el formato es correcto; revise que la clave pertenezca a la misma cuenta de SMTP_USER "
                  "o genere una nueva.", file=sys.stderr)


def send_email(subject, body):
    if DRY_RUN:
        print(f"--- DRY_RUN: correo NO enviado ---\nPara: {ALERT_TO}\nAsunto: {subject}\n{body}")
        return
    if not (SMTP_USER and SMTP_PASSWORD):
        print("ERROR: faltan SMTP_USER / SMTP_PASSWORD; no se puede enviar el correo.", file=sys.stderr)
        sys.exit(2)
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = ALERT_FROM
    msg["To"] = ALERT_TO
    msg.set_content(body)
    ports = [SMTP_PORT] + ([587] if SMTP_PORT == 465 else [])
    for i, port in enumerate(ports):
        try:
            _smtp_send(msg, port)
            break
        except (smtplib.SMTPException, OSError) as e:
            print(f"Fallo SMTP con {SMTP_HOST}:{port}: {type(e).__name__}: {e}", file=sys.stderr)
            if i == len(ports) - 1:
                diagnose()
                raise
    print(f"Correo enviado a {ALERT_TO}: {subject}")


def fmt_duration(seconds):
    m = int(seconds // 60)
    h, m = divmod(m, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def main():
    state = load_state()
    ok, detail = check()
    t = now()
    stamp = t.strftime("%Y-%m-%d %H:%M:%S (hora Colombia)")

    if not ok:
        if state.get("status") != "down":
            state = {"status": "down", "since": t.isoformat(), "last_alert": t.isoformat(), "detail": detail}
            send_email(
                "🔴 ALERTA: SICAU está CAÍDO",
                f"El sitio no está respondiendo correctamente.\n\n"
                f"URL: {URL}\nDetectado: {stamp}\nMotivo: {detail}\n"
                f"Intentos fallidos consecutivos: {ATTEMPTS}\n\n"
                f"Recibirá un recordatorio cada {REMINDER_MINUTES} minutos mientras siga caído "
                f"y un aviso cuando se recupere.",
            )
        else:
            last = datetime.fromisoformat(state["last_alert"])
            if t - last >= timedelta(minutes=REMINDER_MINUTES):
                since = datetime.fromisoformat(state["since"])
                send_email(
                    "🔴 RECORDATORIO: SICAU sigue CAÍDO",
                    f"URL: {URL}\nCaído desde: {since:%Y-%m-%d %H:%M} (hora Colombia)\n"
                    f"Tiempo caído: {fmt_duration((t - since).total_seconds())}\nÚltimo error: {detail}",
                )
                state["last_alert"] = t.isoformat()
                state["detail"] = detail
    else:
        if state.get("status") == "down":
            since = datetime.fromisoformat(state["since"])
            send_email(
                "🟢 RESUELTO: SICAU está en línea nuevamente",
                f"URL: {URL}\nRecuperado: {stamp}\n"
                f"Tiempo total caído: {fmt_duration((t - since).total_seconds())}\nEstado actual: {detail}",
            )
            state = {"status": "up", "last_outage_minutes": round((t - since).total_seconds() / 60)}
        state["status"] = "up"

    save_state(state)
    print(f"Estado: {state['status'].upper()} - {detail}")


if __name__ == "__main__":
    main()
