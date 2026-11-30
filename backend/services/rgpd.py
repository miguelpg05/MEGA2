"""RGPD: aceptación de la política de privacidad, exportación y supresión de datos.

La academia es la responsable del tratamiento. La supresión la ejecuta un
superadministrador desde el panel (el alumno la solicita a la academia), así queda
constancia. La copia de los datos (acceso/portabilidad) también la descarga el
superadmin desde el panel, a petición del alumno.
"""
import os
from services.academia import NOMBRE_ACADEMIA
from models import ahora_utc

from sqlalchemy.orm import Session

from models import (
    IALlamada, MatriculaAccess, Pregunta, RegistroFallo, ReportePregunta, RespuestaAlumno,
    SincronizacionAccess, Tema, TestIntento, TestPlantilla, Usuario,
)

# Cambiar esta versión (variable de entorno) obliga a todos a aceptar de nuevo.
VERSION_PRIVACIDAD = os.getenv("VERSION_PRIVACIDAD", "2026-11")


def debe_aceptar_privacidad(usuario: Usuario) -> bool:
    return usuario.privacidad_version != VERSION_PRIVACIDAD


def registrar_aceptacion(db: Session, usuario: Usuario) -> None:
    usuario.privacidad_aceptada_en = ahora_utc()
    usuario.privacidad_version = VERSION_PRIVACIDAD
    db.commit()



def _iso(fecha):
    return fecha.isoformat() if fecha else None


def exportar_datos(db: Session, usuario: Usuario) -> dict:
    """Todo lo que la plataforma guarda de un usuario (RGPD art. 15 y 20): perfil,
    matrículas, intentos de test, progreso por tema, respuestas, fallos de repaso,
    reportes de erratas y uso de la IA. Lo descarga el superadmin a petición del alumno."""
    from routers.progreso import progreso_por_tema, _indicador

    uid = usuario.id
    nombres_test = dict(db.query(TestPlantilla.id, TestPlantilla.numero_test).all())
    nombres_tema = dict(db.query(Tema.id, Tema.nombre).all())
    respuestas = (
        db.query(RespuestaAlumno.es_correcta, Pregunta.enunciado)
        .outerjoin(Pregunta, Pregunta.id == RespuestaAlumno.pregunta_id)
        .filter(RespuestaAlumno.alumno_id == uid).order_by(RespuestaAlumno.id).all()
    )
    fallos = (
        db.query(RegistroFallo.repasada, Pregunta.enunciado)
        .outerjoin(Pregunta, Pregunta.id == RegistroFallo.pregunta_id)
        .filter(RegistroFallo.alumno_id == uid).order_by(RegistroFallo.id).all()
    )
    intentos = db.query(TestIntento).filter(TestIntento.alumno_id == uid).order_by(TestIntento.id).all()
    ia = db.query(IALlamada).filter(IALlamada.usuario_id == uid).order_by(IALlamada.id).all()
    reportes = db.query(ReportePregunta).filter(ReportePregunta.usuario_id == uid).order_by(ReportePregunta.id).all()
    from models import Curso
    matriculas = [n for (n,) in db.query(Curso.nombre).join(MatriculaAccess, MatriculaAccess.curso_id == Curso.id)
                  .filter(MatriculaAccess.email == (usuario.email or "").lower()).all()]
    progreso = progreso_por_tema(db, uid)
    return {
        "generado_en": _iso(ahora_utc()),
        "responsable": NOMBRE_ACADEMIA,
        "usuario": {
            "nombre": usuario.nombre,
            "email": usuario.email,
            "rol": usuario.rol,
            "cursos": [c.nombre for c in usuario.cursos],
            "acceso_con_google": bool(usuario.google_sub),
            "privacidad_aceptada_en": _iso(usuario.privacidad_aceptada_en),
            "privacidad_version": usuario.privacidad_version,
            "aparece_en_ranking": usuario.mostrar_en_ranking is not False,
        },
        "matriculas_access": matriculas,
        "progreso_por_tema": [
            {"tema": nombres_tema.get(t, f"Tema {t}"), **{k: v for k, v in _indicador(t, n, c).items() if k != "tema_id"}}
            for t, (n, c) in sorted(progreso.items(), key=lambda x: str(nombres_tema.get(x[0], "")))
        ],
        "intentos_de_test": [
            {
                "fecha": _iso(i.fecha_intento),
                "test": nombres_test.get(i.test_plantilla_id) if i.test_plantilla_id else "Personalizado",
                "modo": i.modo,
                "preguntas": i.total_preguntas,
                "fallos_y_en_blanco": i.fallos_ultimo,
                "nota": i.nota,
                "penalizacion_por_fallo": i.penalizacion,
            }
            for i in intentos
        ],
        "respuestas": [{"pregunta": e, "correcta": bool(c)} for c, e in respuestas],
        "fallos_para_repaso": [{"pregunta": e, "repasada": bool(r)} for r, e in fallos],
        "reportes_de_erratas": [
            {"fecha": _iso(r.fecha), "tipo": r.tipo, "comentario": r.comentario, "resuelto": bool(r.resuelto)}
            for r in reportes
        ],
        "uso_de_la_ia": [{"fecha": _iso(x.fecha), "tipo": getattr(x, "tipo", None)} for x in ia],
    }

def suprimir_usuario(db: Session, usuario: Usuario) -> dict:
    """Borrado definitivo de la cuenta y de todo su historial, en UNA transacción.
    Las matrículas del Access de ese correo también se borran (si el alumno sigue en
    el Access, la próxima sincronización las volverá a crear: hay que darle de baja allí)."""
    uid, email = usuario.id, usuario.email
    borrados = {}
    try:
        for nombre, modelo, columna in (
            ("respuestas", RespuestaAlumno, RespuestaAlumno.alumno_id),
            ("fallos", RegistroFallo, RegistroFallo.alumno_id),
            ("intentos", TestIntento, TestIntento.alumno_id),
            ("uso_ia", IALlamada, IALlamada.usuario_id),
            ("reportes", ReportePregunta, ReportePregunta.usuario_id),
        ):
            borrados[nombre] = db.query(modelo).filter(columna == uid).delete(synchronize_session=False)
        borrados["matriculas_access"] = db.query(MatriculaAccess).filter(
            MatriculaAccess.email == (email or "").lower()).delete(synchronize_session=False)
        db.query(ReportePregunta).filter(ReportePregunta.resuelto_por == uid).update(
            {ReportePregunta.resuelto_por: None}, synchronize_session=False)
        db.query(SincronizacionAccess).filter(SincronizacionAccess.usuario_id == uid).update(
            {SincronizacionAccess.usuario_id: None}, synchronize_session=False)
        db.delete(usuario)   # usuario_cursos y puntuaciones caen en cascada
        db.commit()
    except Exception:
        db.rollback()
        raise
    return borrados
