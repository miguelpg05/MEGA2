"""Datos de la academia que usa la plataforma, en un único sitio y configurables por
variables de entorno (valores por defecto = Academia MEGA). Así la misma plataforma
podría desplegarse para otra academia sin tocar el código.

- APP_NAME: nombre de la academia (exportaciones RGPD, textos).
- ALLOWED_EMAIL_DOMAIN (o GOOGLE_HOSTED_DOMAIN, el nombre histórico): dominio de las
  cuentas que pueden entrar (Google y contraseña) y con el que se calculan los correos
  del Access.
- FRONTEND_URL: dirección del frontend en producción (se permite en CORS).
"""
import os

NOMBRE_ACADEMIA = os.getenv("APP_NAME", "Academia MEGA").strip() or "Academia MEGA"
DOMINIO_ACADEMIA = (
    os.getenv("ALLOWED_EMAIL_DOMAIN") or os.getenv("GOOGLE_HOSTED_DOMAIN") or "academiamega.net"
).strip().lower().lstrip("@")
FRONTEND_URL = (os.getenv("FRONTEND_URL") or "https://mega-2-rho.vercel.app").strip().rstrip("/")
