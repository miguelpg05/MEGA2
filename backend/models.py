import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, Column, Integer, String, Boolean, ForeignKey, DateTime as _DateTimeSA, Float, Table, LargeBinary, UniqueConstraint, Index, Text, false, true, text, TypeDecorator
from sqlalchemy.orm import declarative_base, relationship, sessionmaker, deferred
from datetime import datetime, timezone


def ahora_utc() -> datetime:
    """Instante actual en UTC y CON zona horaria (sustituye a datetime.utcnow(), obsoleto)."""
    return datetime.now(timezone.utc)


class DateTime(TypeDecorator):
    """Fecha-hora guardada en UTC (columna `timestamp without time zone`, como siempre:
    no hace falta migración) y devuelta CON zona UTC. Así al convertirla a JSON sale
    «2026-11-30T17:56:00+00:00» y el navegador la pasa bien a la hora de España
    (antes salía sin zona y se interpretaba como hora local: 1-2 h de desfase)."""
    impl = _DateTimeSA
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value

load_dotenv()

# La cadena de conexión SIEMPRE debe venir de la variable de entorno DATABASE_URL
# (configúrala en Render/local .env). Debe empezar por "postgresql://".
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")
if not SQLALCHEMY_DATABASE_URL:
    raise RuntimeError("Falta la variable de entorno DATABASE_URL con la cadena de conexión a la base de datos.")

def normalizar_url_bd(url: str) -> str:
    """Fija el driver psycopg2 (el que instala requirements.txt). SQLAlchemy 2.1
    cambió el driver por defecto de "postgresql://" a psycopg 3, que no está
    instalado: sin esto el backend no arrancaría tras un despliegue limpio."""
    for prefijo in ("postgresql://", "postgres://"):
        if url.startswith(prefijo):
            url = "postgresql+psycopg2://" + url[len(prefijo):]
            break
    return exigir_tls(url)


def exigir_tls(url: str) -> str:
    """Conexiones a un PostgreSQL remoto (Neon) siempre cifradas: añade
    sslmode=require si la URL no indica ningún sslmode. Local (localhost) no se toca."""
    if not url.startswith("postgresql") or "sslmode=" in url:
        return url
    host = url.split("@")[-1].split("/")[0].split(":")[0]
    if host in ("localhost", "127.0.0.1", "") or url.split("?")[0].endswith("@"):
        return url
    return url + ("&" if "?" in url else "?") + "sslmode=require"

SQLALCHEMY_DATABASE_URL = normalizar_url_bd(SQLALCHEMY_DATABASE_URL)

def opciones_engine(url: str) -> dict:
    """Pool de conexiones para PostgreSQL (Neon).
    - pool_pre_ping: comprueba la conexión antes de usarla. Neon se suspende tras
      unos minutos sin uso y corta las conexiones abiertas; sin esto, la primera
      petición tras un rato de inactividad fallaría con un error 500.
    - pool_recycle: renueva las conexiones cada 5 minutos por el mismo motivo.
    - pool_size / max_overflow: conexiones simultáneas (configurables por entorno)."""
    if url.startswith("sqlite"):
        return {}
    return {
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "10")),
        "pool_timeout": 30,
    }

engine = create_engine(SQLALCHEMY_DATABASE_URL, **opciones_engine(SQLALCHEMY_DATABASE_URL))
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Función para abrir y cerrar la conexión con la base de datos
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 0. Cursos (p. ej. "Auxiliar Administrativo del Estado", "Policía Nacional").
# Todo el temario cuelga de un curso, y los usuarios se vinculan a cursos:
#   - "admin" (profesor): los cursos que GESTIONA
#   - "estudiante": los cursos en los que está MATRICULADO
#   - "superadmin": no necesita vínculos, tiene acceso a todos
class Curso(Base):
    __tablename__ = "cursos"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False, index=True)
    descripcion = Column(String, nullable=True)
    # Penalización por cada fallo en MODO EXAMEN (0 = sin penalización, 0.25, 0.33…).
    # Las preguntas en blanco no penalizan. Migración 0010.
    penalizacion_examen = Column(Float, nullable=False, default=0.0, server_default="0")

    temas = relationship("Tema", back_populates="curso")

# Tabla intermedia usuario <-> curso (muchos a muchos)
usuario_cursos = Table(
    "usuario_cursos",
    Base.metadata,
    Column("usuario_id", Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True),
    Column("curso_id", Integer, ForeignKey("cursos.id", ondelete="CASCADE"), primary_key=True),
)

# 1. Tabla de Temas y Bloques
class Tema(Base):
    __tablename__ = "temas"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, index=True)
    bloque = Column(String) # Ej: "Derecho Constitucional", "Derecho Administrativo"
    curso_id = Column(Integer, ForeignKey("cursos.id"), nullable=True, index=True)

    curso = relationship("Curso", back_populates="temas")
    # Relación: Un tema tiene muchas preguntas
    preguntas = relationship("Pregunta", back_populates="tema")
    materiales = relationship("MaterialTema", back_populates="tema", cascade="all, delete-orphan")

# 1b. Material del tema (PDFs). El contenido se guarda en la propia base de datos.
# OJO: Neon (plan free) son 0,5 GB en total; por eso limitamos el tamaño por
# archivo con MAX_PDF_MB. Si el temario crece, conviene mover esto a un
# almacenamiento de objetos (S3/R2) y guardar aquí solo la URL.
class MaterialTema(Base):
    __tablename__ = "materiales_tema"

    id = Column(Integer, primary_key=True, index=True)
    tema_id = Column(Integer, ForeignKey("temas.id", ondelete="CASCADE"), nullable=False, index=True)
    nombre_archivo = Column(String, nullable=False)
    tipo_mime = Column(String, nullable=True)
    tamano_bytes = Column(Integer, nullable=True)
    # deferred: el PDF (hasta MAX_PDF_MB) NO se carga al listar materiales; solo al
    # acceder a él (descarga) o con options(undefer(...)).
    contenido = deferred(Column(LargeBinary, nullable=False))
    fecha_subida = Column(DateTime, default=ahora_utc)
    # Texto extraído del PDF (se guarda al subirlo o la primera vez que se resume),
    # para no volver a procesar el PDF en cada resumen. Migración 0009.
    texto = deferred(Column(Text, nullable=True))

    tema = relationship("Tema", back_populates="materiales")

# 2. Tabla de Preguntas (El corazón de los tests)
class Pregunta(Base):
    __tablename__ = "preguntas"

    id = Column(Integer, primary_key=True, index=True)
    enunciado = Column(String)
    
    # Opciones
    opcion_a = Column(String)
    opcion_b = Column(String)
    opcion_c = Column(String)
    opcion_d = Column(String)
    
    # Lógica de corrección y flashcard
    respuesta_correcta = Column(String) # Ej: "B"
    explicacion = Column(String)
    
    # Relación con el tema al que pertenece
    tema_id = Column(Integer, ForeignKey("temas.id"), index=True)
    test_plantilla_id = Column(Integer, ForeignKey("test_plantillas.id", ondelete="CASCADE"), nullable=True, index=True)
    tema = relationship("Tema", back_populates="preguntas")

# 3. Tabla de Fallos (Para el Modo Repaso Automático y Flashcards)
class RegistroFallo(Base):
    __tablename__ = "registro_fallos"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, index=True)  # alumno (usuarios.id); índice en la migración 0008
    pregunta_id = Column(Integer, ForeignKey("preguntas.id"))
    repasada = Column(Boolean, default=False) # Si está a False, saldrá en el próximo "test de repaso"

    # Un único fallo PENDIENTE por alumno y pregunta (migración 0011). Se inserta con
    # services/repaso.insertar_fallo_pendiente, que ignora el duplicado.
    __table_args__ = (
        Index("uq_registro_fallos_pendiente", "alumno_id", "pregunta_id", unique=True,
              postgresql_where=text("repasada = false"), sqlite_where=text("repasada = 0")),
    )

# 4. Tabla de Puntuaciones (Para Rankings) — UNA fila por usuario (acumulativo)
class Puntuacion(Base):
    __tablename__ = "puntuaciones"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True, nullable=True)
    alumno_nombre = Column(String) # Nombre mostrado en el ranking (se actualiza en cada suma)
    puntos = Column(Integer)       # Puntuación ACUMULADA del usuario
    fecha = Column(String)         # Fecha de la última actualización

# 5. NUEVA: Tabla de Respuestas Generales (Para calcular el Progreso del 0 al 100%)
class RespuestaAlumno(Base):
    __tablename__ = "respuestas_alumnos"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, index=True)
    pregunta_id = Column(Integer, ForeignKey("preguntas.id"), index=True)
    es_correcta = Column(Boolean, default=False)

    # Progreso por tema (última respuesta de cada pregunta del alumno). Migración 0009.
    __table_args__ = (Index("ix_respuestas_alumno_pregunta", "alumno_id", "pregunta_id"),)

# 6. Tabla de Usuarios (Login por Google)
class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String)
    email = Column(String, unique=True, index=True) # unique=True evita que dos se registren con el mismo email
    hashed_password = Column(String, nullable=True) # Histórico: usuarios antiguos con contraseña (ya solo se entra con Google)
    google_sub = Column(String, unique=True, index=True, nullable=True) # ID único de Google (idinfo['sub'])
    sesion_id = Column(String, nullable=True) # Token de la sesión activa actual; cada login lo renueva e invalida el resto
    # "estudiante" | "admin" (profesor: solo sus cursos) | "superadmin" (jefe: todos los cursos)
    rol = Column(String, nullable=False, default="estudiante")

    # True cuando sus cursos los controla la sincronización con el Access de la
    # academia: entonces sus matrículas reflejan siempre lo que diga el Access.
    gestionado_access = Column(Boolean, nullable=False, default=False, server_default=false())

    # RGPD (migración 0009): cuándo y qué versión de la política de privacidad aceptó,
    # y si quiere aparecer en el ranking de la clase.
    privacidad_aceptada_en = Column(DateTime, nullable=True)
    privacidad_version = Column(String(20), nullable=True)
    mostrar_en_ranking = Column(Boolean, nullable=False, default=True, server_default=true())
    # Contraseña temporal puesta por el superadmin: hay que cambiarla al entrar (0010)
    debe_cambiar_contrasena = Column(Boolean, nullable=False, default=False, server_default=false())

    # Cursos que gestiona (si es admin) o en los que está matriculado (si es estudiante)
    cursos = relationship("Curso", secondary=usuario_cursos, backref="usuarios")

# --- TABLAS PARA EL LISTADO DE TESTS ESPECÍFICOS ---

# Tabla intermedia test <-> tema (muchos a muchos): un mismo test puede
# asignarse a VARIOS temas (aparece en el banco de tests de cada uno).
test_plantilla_temas = Table(
    "test_plantilla_temas",
    Base.metadata,
    Column("test_plantilla_id", Integer, ForeignKey("test_plantillas.id", ondelete="CASCADE"), primary_key=True),
    Column("tema_id", Integer, ForeignKey("temas.id", ondelete="CASCADE"), primary_key=True),
)

# 1. Definimos las plantillas de los tests que existen
class TestPlantilla(Base):
    __tablename__ = "test_plantillas"

    id = Column(Integer, primary_key=True, index=True)
    # Nombre del test. Admite CUALQUIER texto ("001", "Simulacro 3", "Repaso bloque I"...).
    # La columna conserva su nombre histórico para no romper datos ni migraciones.
    numero_test = Column(String, unique=True, index=True)
    # Tema PRINCIPAL (el primero asignado). Se mantiene por compatibilidad y es el
    # tema por defecto de las preguntas nuevas del test.
    tema_id = Column(Integer)
    total_preguntas = Column(Integer, default=10) # Cuántas preguntas tiene este test

    # TODOS los temas a los que está asignado (incluye el principal)
    temas = relationship("Tema", secondary=test_plantilla_temas, backref="tests_asignados")

    @property
    def tema_ids(self):
        """IDs de todos sus temas: primero el principal y luego el resto por id.
        Tolera tests antiguos sin filas en la tabla intermedia."""
        resto = sorted(t.id for t in self.temas if t.id != self.tema_id)
        return ([self.tema_id] if self.tema_id is not None else []) + resto

# 2. Guardamos cada intento real que hace un alumno
class TestIntento(Base):
    __tablename__ = "test_intentos"

    id = Column(Integer, primary_key=True, index=True)
    alumno_id = Column(Integer, index=True) # Quién lo hizo
    test_plantilla_id = Column(Integer, index=True) # Qué test hizo
    fecha_intento = Column(DateTime, default=ahora_utc) # Cuándo lo hizo
    fallos_ultimo = Column(Integer) # Cuántos fallos tuvo en ESTE intento
    # Nº de preguntas de ESTE intento (en tests personalizados no hay plantilla).
    total_preguntas = Column(Integer, nullable=True)
    # "practica" | "examen" (None en intentos antiguos)
    modo = Column(String, nullable=True)
    # True si el test lo configuró el propio alumno ("Personaliza tu test")
    personalizado = Column(Boolean, nullable=True, default=False)
    # Nota /10 calculada por el servidor y penalización por fallo aplicada (0010).
    # None en intentos antiguos.
    nota = Column(Float, nullable=True)
    penalizacion = Column(Float, nullable=True)

# --- SINCRONIZACIÓN CON EL ACCESS DE LA ACADEMIA ---

# Matrículas tal como figuran en el Access (una fila por alumno y curso), indexadas
# por el correo @academiamega.net. Existen aunque el alumno no haya entrado nunca:
# al iniciar sesión con Google se le asignan automáticamente estos cursos.
class MatriculaAccess(Base):
    __tablename__ = "matriculas_access"
    __table_args__ = (UniqueConstraint("email", "curso_id", name="uq_matricula_access_email_curso"),)

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, nullable=False, index=True)      # siempre en minúsculas
    curso_id = Column(Integer, ForeignKey("cursos.id", ondelete="CASCADE"), nullable=False, index=True)
    access_id = Column(String, nullable=True)                # nº de alumno en el Access
    nombre = Column(String, nullable=True)
    fecha_sync = Column(DateTime, default=ahora_utc)

# Histórico de sincronizaciones (quién, cuándo y qué cambió)
class SincronizacionAccess(Base):
    __tablename__ = "sincronizaciones_access"

    id = Column(Integer, primary_key=True, index=True)
    fecha = Column(DateTime, default=ahora_utc, index=True)
    usuario_id = Column(Integer, nullable=True)
    archivo = Column(String, nullable=True)
    alumnos = Column(Integer, default=0)
    matriculas = Column(Integer, default=0)
    altas = Column(Integer, default=0)
    bajas = Column(Integer, default=0)
    errores = Column(Integer, default=0)

# 3. Registro de llamadas a la IA (Gemini) para dar visibilidad de uso y coste
class IALlamada(Base):
    __tablename__ = "ia_llamadas"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, index=True)
    tipo = Column(String) # "resumen" (histórico: "esquema")
    tokens_totales = Column(Integer, nullable=True) # Si la respuesta de Gemini reporta uso de tokens
    fecha = Column(DateTime, default=ahora_utc, index=True)

# El esquema de la base de datos lo gestiona Alembic (ver carpeta `alembic/`).
# Ejecuta `alembic upgrade head` para crear/actualizar las tablas.
# (Antes aquí se hacía `Base.metadata.create_all(bind=engine)`, que se ha retirado
# para tener una única fuente de verdad del esquema y migraciones versionadas.)

# --- REPORTES DE ERRATAS ---
# Un alumno avisa de que una pregunta tiene un error. El profesorado de ese curso
# los revisa en el panel y los marca como resueltos (migración 0010).
TIPOS_REPORTE = ("respuesta_incorrecta", "normativa_desactualizada", "errata", "otro")


class ReportePregunta(Base):
    __tablename__ = "reportes_pregunta"

    id = Column(Integer, primary_key=True, index=True)
    pregunta_id = Column(Integer, ForeignKey("preguntas.id", ondelete="CASCADE"), nullable=False, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True)
    tipo = Column(String(40), nullable=False, default="errata")
    comentario = Column(String(1000), nullable=True)
    resuelto = Column(Boolean, nullable=False, default=False, server_default=false(), index=True)
    fecha = Column(DateTime, default=ahora_utc, index=True)
    resuelto_por = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    fecha_resolucion = Column(DateTime, nullable=True)
    nota_resolucion = Column(String(1000), nullable=True)
