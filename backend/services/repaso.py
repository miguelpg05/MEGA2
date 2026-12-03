"""Mazo de repaso: alta de fallos pendientes sin duplicados.

La migración 0011 crea el índice único parcial `uq_registro_fallos_pendiente`
(alumno_id, pregunta_id) WHERE repasada = false. Aquí se inserta con
«ON CONFLICT DO NOTHING»: si otra petición ya dejó ese fallo pendiente (doble envío,
o Práctica registrando un fallo mientras se entrega), no se crea otra carta ni se
rompe la transacción.
"""
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from models import RegistroFallo


def insertar_fallo_pendiente(db: Session, alumno_id: int, pregunta_id: int) -> None:
    """Añade el fallo al mazo si no estaba pendiente ya. No hace commit."""
    dialecto = db.get_bind().dialect.name
    insertar = postgresql.insert if dialecto == "postgresql" else sqlite.insert
    db.execute(
        insertar(RegistroFallo)
        .values(alumno_id=alumno_id, pregunta_id=pregunta_id, repasada=False)
        .on_conflict_do_nothing()
    )
