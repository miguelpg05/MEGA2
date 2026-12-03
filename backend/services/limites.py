"""Límites de peticiones (anti abuso) con slowapi, en memoria del proceso.

- Login con contraseña / registro / Google: por IP (generosos, porque los alumnos
  de una misma academia pueden compartir la IP de la wifi) + bloqueo por CUENTA
  tras varios intentos fallidos (ver `IntentosFallidos`), que es lo que de verdad
  frena a quien prueba contraseñas.
- IA: por usuario (se identifica por el token), para que nadie agote el cupo diario
  de toda la academia.
Nota: el almacenamiento es en memoria; con varios procesos/instancias cada uno lleva
su cuenta (para eso habría que usar Redis: `storage_uri`).
"""
import os
import threading
import time
from collections import deque

from fastapi import Request
from fastapi.responses import JSONResponse
from jose import jwt
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

LIMITES_ACTIVOS = os.getenv("LIMITES_ACTIVOS", "1").lower() not in ("0", "false", "no")

LIMITE_LOGIN = os.getenv("LIMITE_LOGIN", "20/minute")
LIMITE_REGISTRO = os.getenv("LIMITE_REGISTRO", "5/minute")
LIMITE_GOOGLE = os.getenv("LIMITE_GOOGLE", "30/minute")
LIMITE_IA = os.getenv("LIMITE_IA", "5/minute;40/day")


# Cabecera con la IP del cliente que pone un proxy de confianza. Render va detrás de
# Cloudflare, que SOBRESCRIBE cf-connecting-ip (el cliente no puede falsificarla).
# Vacía = no se usa ninguna cabecera de este tipo.
CABECERA_IP_CLIENTE = os.getenv("CABECERA_IP_CLIENTE", "cf-connecting-ip").strip().lower()
# Nº de proxies propios que AÑADEN su entrada al final de X-Forwarded-For. La IP fiable
# es la que está en esa posición contando desde la derecha: lo que haya a la izquierda
# lo puede escribir el propio cliente (antes se tomaba el PRIMER valor y bastaba con
# mandar otro X-Forwarded-For para saltarse los límites por IP).
try:
    PROXIES_CONFIABLES = max(1, int(os.getenv("PROXIES_CONFIABLES", "1")))
except ValueError:
    PROXIES_CONFIABLES = 1


def ip_cliente(request: Request) -> str:
    """IP real del cliente detrás del proxy de Render/Cloudflare."""
    if CABECERA_IP_CLIENTE:
        valor = request.headers.get(CABECERA_IP_CLIENTE)
        if valor and valor.strip():
            return valor.strip()
    reenviada = request.headers.get("x-forwarded-for")
    if reenviada:
        saltos = [p.strip() for p in reenviada.split(",") if p.strip()]
        if saltos:
            return saltos[-min(PROXIES_CONFIABLES, len(saltos))]
    return request.client.host if request.client else "desconocida"


def clave_usuario(request: Request) -> str:
    """Usuario del token (sin validar firma: solo sirve para contar peticiones;
    la autenticación real la hace get_current_user). Si no hay token, la IP."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            sub = jwt.get_unverified_claims(auth[7:]).get("sub")
            if sub:
                return f"usuario:{sub}"
        except Exception:
            pass
    return f"ip:{ip_cliente(request)}"


limiter = Limiter(key_func=ip_cliente, enabled=LIMITES_ACTIVOS)


def respuesta_limite_superado(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    if request.url.path.startswith("/api/ia/"):
        detalle = "Has pedido muchos resúmenes seguidos. Espera un poco y vuelve a intentarlo."
    else:
        detalle = "Demasiados intentos seguidos. Espera un minuto y vuelve a intentarlo."
    return JSONResponse(status_code=429, content={"detail": detalle})


class IntentosFallidos:
    """Bloquea una cuenta tras `maximo` contraseñas erróneas en `ventana` segundos.

    Seguro entre hilos (los endpoints `def` corren en el threadpool) y con memoria
    acotada: consultar una cuenta NO crea entradas y, si se acumulan muchas claves
    (p. ej. alguien probando miles de correos inventados), se purgan las caducadas."""

    MAX_CLAVES = 10_000

    def __init__(self, maximo: int = 5, ventana: int = 15 * 60):
        self.maximo = maximo
        self.ventana = ventana
        self._fallos = {}
        self._lock = threading.Lock()

    def _vigentes(self, cola: deque, ahora: float) -> deque:
        while cola and ahora - cola[0] > self.ventana:
            cola.popleft()
        return cola

    def _purgar(self, ahora: float) -> None:
        for clave in [c for c, cola in self._fallos.items() if not self._vigentes(cola, ahora)]:
            del self._fallos[clave]

    def bloqueada(self, email: str) -> bool:
        if not LIMITES_ACTIVOS:
            return False
        with self._lock:
            cola = self._fallos.get((email or "").lower())
            return bool(cola) and len(self._vigentes(cola, time.monotonic())) >= self.maximo

    def registrar_fallo(self, email: str) -> None:
        clave = (email or "").lower()
        ahora = time.monotonic()
        with self._lock:
            if clave not in self._fallos and len(self._fallos) >= self.MAX_CLAVES:
                self._purgar(ahora)
            self._vigentes(self._fallos.setdefault(clave, deque()), ahora).append(ahora)

    def limpiar(self, email: str = None) -> None:
        with self._lock:
            if email is None:
                self._fallos.clear()
            else:
                self._fallos.pop((email or "").lower(), None)


intentos_login = IntentosFallidos()
