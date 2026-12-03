import os
import json
import secrets
from urllib.request import urlopen
from urllib.parse import urlencode
from urllib.error import URLError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from jose import jwt, JWTError, ExpiredSignatureError
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from datetime import timedelta
from models import ahora_utc

from models import get_db, Usuario
from schemas import UsuarioRegistro, UsuarioLogin, GoogleLogin, Token, UsuarioActual, RankingVisible, CambioContrasena
from services import rgpd

from services.matriculas import aplicar_matriculas_usuario
from services.limites import limiter, intentos_login, LIMITE_LOGIN, LIMITE_REGISTRO, LIMITE_GOOGLE

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])

# Configuración de Seguridad
# SECRET_KEY firma los tokens de sesión: sin ella (o con una de ejemplo) cualquiera
# podría fabricar un token de administrador. Por eso el backend NO arranca sin una
# clave larga y propia (en Render: Environment > SECRET_KEY > Generate).
CLAVES_DE_EJEMPLO = {
    "mi_clave_super_secreta_para_el_mvp",
    "cambia-esto-por-una-clave-larga-y-aleatoria",
}
LONGITUD_MINIMA_SECRET_KEY = 32


def cargar_secret_key(valor) -> str:
    clave = (valor or "").strip()
    if not clave or clave in CLAVES_DE_EJEMPLO or len(clave) < LONGITUD_MINIMA_SECRET_KEY:
        raise RuntimeError(
            "Falta SECRET_KEY o es insegura: define en el entorno una clave aleatoria de al menos "
            f"{LONGITUD_MINIMA_SECRET_KEY} caracteres (en Render: Environment > SECRET_KEY > Generate)."
        )
    return clave


SECRET_KEY = cargar_secret_key(os.getenv("SECRET_KEY"))
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7 # El token durará 1 semana entera

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
from services.academia import DOMINIO_ACADEMIA
DOMINIO_PERMITIDO = DOMINIO_ACADEMIA   # ALLOWED_EMAIL_DOMAIN / GOOGLE_HOSTED_DOMAIN

# Bootstrap de roles por variables de entorno (listas de emails separados por comas).
# Al iniciar sesión, estos emails se promocionan automáticamente al rol indicado.
def _parse_emails(valor):
    return {e.strip().lower() for e in (valor or "").split(",") if e.strip()}

ADMIN_EMAILS = _parse_emails(os.getenv("ADMIN_EMAILS"))
PROFESOR_EMAILS = _parse_emails(os.getenv("PROFESOR_EMAILS"))

# Roles por alcance:
#   estudiante  -> solo los cursos en los que está matriculado
#   admin       -> profesor: gestiona SOLO los cursos que tiene asignados
#   superadmin  -> jefe de la academia: acceso total a todos los cursos
ROL_ESTUDIANTE = "estudiante"
ROL_ADMIN = "admin"
ROL_SUPERADMIN = "superadmin"
ROLES_VALIDOS = (ROL_ESTUDIANTE, ROL_ADMIN, ROL_SUPERADMIN)

_NIVEL_ROL = {ROL_ESTUDIANTE: 0, ROL_ADMIN: 1, ROL_SUPERADMIN: 2}

def _rol_por_entorno(email: str) -> str:
    e = email.lower()
    if e in ADMIN_EMAILS:        # jefes de la academia
        return ROL_SUPERADMIN
    if e in PROFESOR_EMAILS:     # profesores
        return ROL_ADMIN
    return ROL_ESTUDIANTE

def _aplicar_promocion_rol(db_user: Usuario) -> None:
    """Promociona el rol del usuario según ADMIN_EMAILS/PROFESOR_EMAILS.
    Nunca degrada un rol asignado manualmente desde el panel."""
    rol_entorno = _rol_por_entorno(db_user.email)
    if _NIVEL_ROL.get(rol_entorno, 0) > _NIVEL_ROL.get(db_user.rol or ROL_ESTUDIANTE, 0):
        db_user.rol = rol_entorno

# Encriptado de contraseñas (para el acceso por email + contraseña)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


# Hash de relleno: si el email no existe se comprueba la contraseña contra él para que
# la respuesta tarde lo mismo y no delate qué cuentas existen.
_HASH_RELLENO = None


def _verificar_sin_delatar(password: str, hashed_password) -> bool:
    global _HASH_RELLENO
    if hashed_password:
        return verify_password(password, hashed_password)
    if _HASH_RELLENO is None:
        _HASH_RELLENO = get_password_hash(secrets.token_hex(16))
    verify_password(password, _HASH_RELLENO)
    return False


def normalizar_email(email) -> str:
    """Los correos se guardan y comparan en minúsculas y sin espacios."""
    return (email or "").strip().lower()


def _usuario_por_email(db: Session, email: str):
    """Usuario por email sin distinguir mayúsculas. Si hubiera cuentas antiguas que solo
    se diferencian en mayúsculas («Profe@…» y «profe@…»), gana la que coincide
    exactamente con el email normalizado y, si no, la más antigua: siempre la misma."""
    email = normalizar_email(email)
    return (
        db.query(Usuario)
        .filter(func.lower(Usuario.email) == email)
        .order_by((Usuario.email == email).desc(), Usuario.id)
        .first()
    )

bearer_scheme = HTTPBearer(auto_error=False)

def _crear_sesion(db: Session, usuario: Usuario) -> str:
    """Genera una nueva sesión y la guarda como la ÚNICA sesión válida del usuario,
    invalidando automáticamente cualquier token emitido antes (otro dispositivo)."""
    usuario.sesion_id = secrets.token_hex(16)
    db.commit()
    return usuario.sesion_id

def create_access_token(usuario_id: int, sesion_id: str):
    expire = ahora_utc() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode = {"sub": str(usuario_id), "sid": sesion_id, "exp": expire}
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(
    credenciales: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    # La cabecera X-Motivo-Sesion le dice al frontend qué aviso mostrar en el login:
    #   caducada         -> el token ha expirado (dura 7 días)
    #   otro_dispositivo -> se inició sesión con la misma cuenta en otro sitio
    #   cerrada          -> token no válido, usuario borrado o sesión cerrada
    def no_autorizado(motivo: str, detalle: str) -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detalle,
            headers={"X-Motivo-Sesion": motivo},
        )

    if not credenciales:
        raise no_autorizado("cerrada", "Sesión no válida. Inicia sesión de nuevo.")
    try:
        payload = jwt.decode(credenciales.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        usuario_id = int(payload.get("sub"))
        sesion_id = payload.get("sid")
    except ExpiredSignatureError:
        raise no_autorizado("caducada", "Tu sesión ha caducado. Inicia sesión de nuevo.")
    except (JWTError, TypeError, ValueError):
        raise no_autorizado("cerrada", "Sesión no válida. Inicia sesión de nuevo.")

    usuario = db.query(Usuario).filter(Usuario.id == usuario_id).first()
    if not usuario or not sesion_id or not usuario.sesion_id:
        raise no_autorizado("cerrada", "Tu sesión se ha cerrado. Inicia sesión de nuevo.")
    if usuario.sesion_id != sesion_id:
        # Hay una sesión más reciente: se ha iniciado sesión en otro dispositivo
        raise no_autorizado(
            "otro_dispositivo",
            "Tu sesión se ha cerrado porque se ha iniciado sesión en otro dispositivo.",
        )
    _liberar_conexion(db)
    return usuario


def _liberar_conexion(db: Session) -> None:
    """Cierra la transacción de solo lectura de la autenticación para DEVOLVER la
    conexión al pool antes de que FastAPI pase al endpoint (que se ejecuta en otro
    hilo del threadpool). Sin esto, en picos de tráfico cada petición retenía una
    conexión mientras esperaba hilo y las demás esperaban conexión: bloqueo de 30 s
    y errores 500 «QueuePool limit ... timed out». Los datos del usuario se conservan
    (no se expiran) y la siguiente consulta del endpoint pide conexión de nuevo."""
    expira = db.expire_on_commit
    db.expire_on_commit = False
    try:
        db.commit()
    finally:
        db.expire_on_commit = expira


def es_superadmin(usuario: Usuario) -> bool:
    return usuario.rol == ROL_SUPERADMIN

def require_gestor(usuario: Usuario = Depends(get_current_user)) -> Usuario:
    """Gestión de contenido: administradores (profesores) y superadministradores.
    El alcance por curso se comprueba después con `verificar_acceso_curso`."""
    if usuario.rol not in (ROL_ADMIN, ROL_SUPERADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Requiere rol de administrador.")
    return usuario

def require_superadmin(usuario: Usuario = Depends(get_current_user)) -> Usuario:
    """Solo superadministradores: gestión de cursos, usuarios y roles."""
    if usuario.rol != ROL_SUPERADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Requiere rol de superadministrador.")
    return usuario

def cursos_permitidos_ids(usuario: Usuario):
    """IDs de los cursos a los que el usuario tiene acceso.
    Devuelve None si es superadmin (acceso a TODOS los cursos)."""
    if es_superadmin(usuario):
        return None
    return [c.id for c in usuario.cursos]

def verificar_acceso_curso(usuario: Usuario, curso_id) -> None:
    """Lanza 403 si el usuario no puede gestionar ese curso."""
    if es_superadmin(usuario):
        return
    if curso_id is None or curso_id not in [c.id for c in usuario.cursos]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a este curso.",
        )

def _validar_dominio_academia(email: str):
    if not email.lower().endswith(f"@{DOMINIO_PERMITIDO}"):
        raise HTTPException(
            status_code=400,
            detail=f"Solo se admiten cuentas del correo de la academia (@{DOMINIO_PERMITIDO}).",
        )

# El acceso admite DOS vías, ambas restringidas al dominio @academiamega.net:
#   1) Email + contraseña (registro/login).
#   2) Google (OAuth2 con selector de cuenta forzado; el backend valida el access_token).
# El rol (alumno/profesor/admin) se asigna/promociona según ADMIN_EMAILS/PROFESOR_EMAILS.

# Los alumnos entran SIEMPRE con Google. El acceso con contraseña queda para
# profesores y administradores (y para las cuentas de demostración *.demo@… y de prueba).
MENSAJE_ALUMNOS_GOOGLE = "Los alumnos acceden con «Continuar con Google» usando su cuenta de la academia."

def _es_cuenta_demo(email: str) -> bool:
    return (email or "").lower().endswith(".demo@" + DOMINIO_PERMITIDO.lower())


# Cuentas de alumno de prueba que pueden entrar con contraseña (además de las *.demo@…).
# Configurable con CUENTAS_PRUEBA_EMAILS (emails separados por comas).
CUENTAS_PRUEBA_EMAILS = _parse_emails(os.getenv("CUENTAS_PRUEBA_EMAILS", f"estudiante@{DOMINIO_PERMITIDO}"))

def _alumno_puede_usar_contrasena(email: str) -> bool:
    return _es_cuenta_demo(email) or (email or "").lower() in CUENTAS_PRUEBA_EMAILS

# --- Contraseñas ---------------------------------------------------------------
LONGITUD_MINIMA_CONTRASENA = 10
# Alfabeto de las contraseñas temporales: sin caracteres que se confunden (0/O, 1/l/I)
_ALFABETO_TEMPORAL = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"


def validar_contrasena(password: str) -> None:
    """Política mínima: 10 caracteres, con al menos una letra y un número."""
    p = password or ""
    if len(p) < LONGITUD_MINIMA_CONTRASENA or not any(c.isalpha() for c in p) or not any(c.isdigit() for c in p):
        raise HTTPException(
            status_code=400,
            detail=f"La contraseña debe tener al menos {LONGITUD_MINIMA_CONTRASENA} caracteres e incluir letras y números.",
        )


def generar_contrasena_temporal() -> str:
    """12 caracteres aleatorios en 3 grupos («Kp7m-Rx2a-9TqE»), fáciles de dictar."""
    while True:
        bruto = "".join(secrets.choice(_ALFABETO_TEMPORAL) for _ in range(12))
        if any(c.isdigit() for c in bruto) and any(c.isalpha() for c in bruto):
            return f"{bruto[:4]}-{bruto[4:8]}-{bruto[8:]}"


# El registro público con contraseña está CERRADO: como no se verifica el buzón,
# cualquiera podría registrar antes que él el correo de un profesor de PROFESOR_EMAILS
# y quedarse con su rol. El superadmin da de alta al profesorado desde el panel
# (POST /api/admin/usuarios) con una contraseña temporal. REGISTRO_ABIERTO=1 lo reabre.
REGISTRO_ABIERTO = os.getenv("REGISTRO_ABIERTO", "0").strip() == "1"
MENSAJE_REGISTRO_CERRADO = ("El alta de profesorado la hace la dirección de la academia desde el panel. "
                            "Pídele que te cree la cuenta: recibirás una contraseña temporal.")


# ENDPOINT: REGISTRO con email + contraseña (solo profesores y administradores)
@router.post("/registro")
@limiter.limit(LIMITE_REGISTRO)
def registrar_usuario(request: Request, usuario: UsuarioRegistro, db: Session = Depends(get_db)):
    if not REGISTRO_ABIERTO:
        raise HTTPException(status_code=403, detail=MENSAJE_REGISTRO_CERRADO)
    usuario.email = normalizar_email(usuario.email)
    _validar_dominio_academia(usuario.email)
    if _rol_por_entorno(usuario.email) == ROL_ESTUDIANTE:
        raise HTTPException(
            status_code=403,
            detail="El registro con contraseña es solo para profesores y administradores. " + MENSAJE_ALUMNOS_GOOGLE,
        )

    validar_contrasena(usuario.password)

    db_user = _usuario_por_email(db, usuario.email)
    if db_user:
        raise HTTPException(status_code=400, detail="Este email ya está registrado")

    nuevo_usuario = Usuario(
        nombre=usuario.nombre,
        email=usuario.email,
        hashed_password=get_password_hash(usuario.password),
        rol=_rol_por_entorno(usuario.email),
    )
    db.add(nuevo_usuario)
    try:
        db.commit()
    except IntegrityError:  # otra petición lo registró a la vez
        db.rollback()
        raise HTTPException(status_code=400, detail="Este email ya está registrado")
    return {"mensaje": "Usuario creado con éxito. ¡Ya puedes iniciar sesión!"}

# ENDPOINT: LOGIN con email + contraseña
@router.post("/login", response_model=Token)
@limiter.limit(LIMITE_LOGIN)
def iniciar_sesion(request: Request, usuario: UsuarioLogin, db: Session = Depends(get_db)):
    # Tras 5 contraseñas erróneas en 15 minutos, la cuenta se bloquea un rato
    email = normalizar_email(usuario.email)
    if intentos_login.bloqueada(email):
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos fallidos con esta cuenta. Espera 15 minutos y vuelve a intentarlo.",
        )
    db_user = _usuario_por_email(db, email)
    if not _verificar_sin_delatar(usuario.password, db_user.hashed_password if db_user else None):
        intentos_login.registrar_fallo(email)
        raise HTTPException(status_code=400, detail="Email o contraseña incorrectos")
    intentos_login.limpiar(email)

    _aplicar_promocion_rol(db_user)  # por si el email entró en ADMIN_EMAILS tras registrarse
    if db_user.rol == ROL_ESTUDIANTE and not _alumno_puede_usar_contrasena(db_user.email):
        raise HTTPException(status_code=403, detail=MENSAJE_ALUMNOS_GOOGLE)
    sesion_id = _crear_sesion(db, db_user)
    token_sesion = create_access_token(db_user.id, sesion_id)

    return {
        "access_token": token_sesion,
        "token_type": "bearer",
        "usuario_id": db_user.id,
        "nombre": db_user.nombre,
    }

def _verificar_access_token_google(access_token: str) -> dict:
    """Valida un access token de Google (endpoint tokeninfo) y devuelve su info.
    Comprueba que el token fue emitido para NUESTRO client_id, evitando ataques de
    sustitución de token (que alguien use un token válido de otra aplicación)."""
    url = "https://oauth2.googleapis.com/tokeninfo?" + urlencode({"access_token": access_token})
    try:
        with urlopen(url, timeout=10) as resp:
            info = json.loads(resp.read().decode())
    except (URLError, TimeoutError, OSError, ValueError):
        # URLError incluye el 400 de Google (token caducado); TimeoutError/OSError, que
        # Google no responda a tiempo; ValueError, una respuesta que no es JSON.
        raise HTTPException(status_code=401, detail="Token de Google inválido o caducado.")

    if info.get("aud") != GOOGLE_CLIENT_ID and info.get("azp") != GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=401, detail="Token de Google no emitido para esta aplicación.")
    return info

# ENDPOINT 1: LOGIN con Google (restringido al dominio de la academia)
@router.post("/google", response_model=Token)
@limiter.limit(LIMITE_GOOGLE)
def iniciar_sesion_google(request: Request, datos: GoogleLogin, db: Session = Depends(get_db)):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=500, detail="El login con Google no está configurado en el servidor.")

    if datos.access_token:
        # Flujo nuevo (OAuth2 con selector de cuenta)
        info = _verificar_access_token_google(datos.access_token)
        email = info.get("email")
        email_verificado = str(info.get("email_verified")).lower() == "true"
        google_sub = info.get("sub")
        nombre = (email or "").split("@")[0]
    elif datos.credential:
        # Compatibilidad: flujo antiguo con id_token
        try:
            idinfo = google_id_token.verify_oauth2_token(
                datos.credential, google_requests.Request(), GOOGLE_CLIENT_ID
            )
        except ValueError:
            raise HTTPException(status_code=401, detail="Token de Google inválido o caducado.")
        email = idinfo.get("email")
        email_verificado = bool(idinfo.get("email_verified"))
        google_sub = idinfo.get("sub")
        nombre = idinfo.get("name") or (email or "").split("@")[0]
    else:
        raise HTTPException(status_code=400, detail="Falta el token de Google.")

    if not email:
        raise HTTPException(status_code=401, detail="No se pudo obtener el email de Google.")
    if not email_verificado:
        raise HTTPException(status_code=401, detail="El email de Google no está verificado.")
    email = normalizar_email(email)
    _validar_dominio_academia(email)

    db_user = _usuario_por_email(db, email)
    if not db_user:
        db_user = Usuario(
            nombre=nombre,
            email=email,
            hashed_password=None,
            google_sub=google_sub,
            rol=_rol_por_entorno(email),
        )
        db.add(db_user)
        try:
            db.commit()
        except IntegrityError:
            # Doble clic: otra petición creó la cuenta a la vez. Se usa la que ya existe.
            db.rollback()
            db_user = _usuario_por_email(db, email)
            if not db_user:
                raise HTTPException(status_code=409, detail="No se pudo crear la cuenta. Vuelve a intentarlo.")
    # Cuenta ya existente (o recién creada por la otra petición): sin cambios si es nueva
    if not db_user.google_sub and google_sub:
        db_user.google_sub = google_sub
    _aplicar_promocion_rol(db_user)  # nunca degrada un rol asignado desde el panel
    db.commit()

    # Cursos según el Access de la academia (solo alumnos gestionados por la sincronización)
    if aplicar_matriculas_usuario(db, db_user):
        db.commit()

    sesion_id = _crear_sesion(db, db_user)
    token_sesion = create_access_token(db_user.id, sesion_id)

    return {
        "access_token": token_sesion,
        "token_type": "bearer",
        "usuario_id": db_user.id,
        "nombre": db_user.nombre,
    }

# ENDPOINT 4: Quién soy (para que el frontend valide la sesión al cargar)
@router.get("/me", response_model=UsuarioActual)
def usuario_actual(usuario: Usuario = Depends(get_current_user)):
    return {
        "usuario_id": usuario.id,
        "nombre": usuario.nombre,
        "email": usuario.email,
        "rol": usuario.rol,
        "cursos": [{"id": c.id, "nombre": c.nombre} for c in usuario.cursos],
        "debe_aceptar_privacidad": rgpd.debe_aceptar_privacidad(usuario),
        "privacidad_version": rgpd.VERSION_PRIVACIDAD,
        "mostrar_en_ranking": usuario.mostrar_en_ranking is not False,
        "debe_cambiar_contrasena": bool(usuario.debe_cambiar_contrasena),
        "tiene_contrasena": bool(usuario.hashed_password),
    }


@router.post("/cambiar-contrasena")
def cambiar_contrasena(datos: CambioContrasena, usuario: Usuario = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    """El propio usuario cambia su contraseña (obligatorio tras una temporal)."""
    u = db.get(Usuario, usuario.id)
    if not u.hashed_password:
        raise HTTPException(status_code=400, detail="Tu cuenta entra con Google y no tiene contraseña.")
    # Mismo bloqueo que el login: con una sesión abierta no se puede probar la
    # contraseña actual sin límite.
    clave_intentos = f"cambio:{u.id}"
    if intentos_login.bloqueada(clave_intentos):
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos fallidos con esta cuenta. Espera 15 minutos y vuelve a intentarlo.",
        )
    if not verify_password(datos.actual, u.hashed_password):
        intentos_login.registrar_fallo(clave_intentos)
        raise HTTPException(status_code=400, detail="La contraseña actual no es correcta.")
    intentos_login.limpiar(clave_intentos)
    if datos.nueva == datos.actual:
        raise HTTPException(status_code=400, detail="La nueva contraseña debe ser distinta de la actual.")
    validar_contrasena(datos.nueva)
    u.hashed_password = get_password_hash(datos.nueva)
    u.debe_cambiar_contrasena = False
    db.commit()
    return {"mensaje": "Contraseña cambiada."}


# --- RGPD -------------------------------------------------------------------
@router.post("/privacidad/aceptar")
def aceptar_privacidad(usuario: Usuario = Depends(get_current_user), db: Session = Depends(get_db)):
    """Registra que el usuario acepta la versión vigente de la política de privacidad."""
    rgpd.registrar_aceptacion(db, db.get(Usuario, usuario.id))
    return {"aceptada": True, "version": rgpd.VERSION_PRIVACIDAD}


@router.put("/ranking")
def cambiar_visibilidad_ranking(datos: RankingVisible, usuario: Usuario = Depends(get_current_user),
                                db: Session = Depends(get_db)):
    """El alumno decide si aparece (como «Nombre I.») en el ranking de su clase."""
    from routers.ranking import invalidar_cache_ranking
    u = db.get(Usuario, usuario.id)
    u.mostrar_en_ranking = bool(datos.visible)
    db.commit()
    for c in usuario.cursos:
        invalidar_cache_ranking(c.id)
    return {"mostrar_en_ranking": u.mostrar_en_ranking}

# ENDPOINT 5: LOGOUT (invalida la sesión en el servidor, no solo en el navegador)
@router.post("/logout")
def cerrar_sesion(usuario: Usuario = Depends(get_current_user), db: Session = Depends(get_db)):
    usuario.sesion_id = None
    db.commit()
    return {"mensaje": "Sesión cerrada"}