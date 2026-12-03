"""Aplicación de las matrículas del Access a los usuarios de la plataforma.

Solo afecta a usuarios con rol «estudiante». Profesores y administradores
gestionan sus cursos desde el panel y nunca los toca la sincronización.
Los alumnos que nunca han aparecido en el Access (p. ej. cuentas de demo
creadas a mano) tampoco se tocan: solo los marcados `gestionado_access`.
"""
from sqlalchemy.orm import Session

from models import Curso, MatriculaAccess, Usuario

ROL_ESTUDIANTE = "estudiante"


def aplicar_matriculas_usuario(db: Session, usuario: Usuario) -> bool:
    """Ajusta los cursos de un alumno a lo que dice el Access (se llama al iniciar
    sesión). Devuelve True si el usuario lo gestiona el Access. No hace commit."""
    if usuario.rol != ROL_ESTUDIANTE or not usuario.email:
        return False
    filas = db.query(MatriculaAccess).filter(MatriculaAccess.email == usuario.email.lower()).all()
    if not filas and not usuario.gestionado_access:
        return False  # alumno ajeno al Access: no se toca
    ids = {f.curso_id for f in filas}
    cursos_por_id = {c.id: c for c in db.query(Curso).filter(Curso.id.in_(ids or [-1])).all()}
    nombre = next((f.nombre for f in filas if f.nombre), None)
    aplicar_cursos_access(usuario, ids, nombre, cursos_por_id)
    return True


def aplicar_cursos_access(usuario: Usuario, curso_ids, nombre, cursos_por_id: dict) -> None:
    """Deja al alumno exactamente con `curso_ids` (cursos ya cargados en
    `cursos_por_id`) y lo marca como gestionado por el Access. La sincronización
    la llama con todo precargado para no hacer consultas por alumno. No hace commit."""
    usuario.cursos = [cursos_por_id[c] for c in sorted(curso_ids) if c in cursos_por_id]
    usuario.gestionado_access = True
    if nombre:
        usuario.nombre = nombre  # el nombre del Access es mejor que el alias del correo
