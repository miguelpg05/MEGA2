"""Un único fallo PENDIENTE por alumno y pregunta (mazo de repaso).

`/api/test/entregar` y `/api/test/fallo` comprobaban «¿ya está pendiente?» y luego
insertaban: dos peticiones a la vez (doble envío, o Práctica registrando un fallo
mientras se entrega) podían crear cartas duplicadas. Este índice único PARCIAL lo
impide en la propia base de datos.

Antes de crearlo se marcan como repasados los duplicados pendientes que ya existan
(se conserva el de menor id de cada alumno+pregunta): el mazo sigue mostrando una
carta por pregunta, igual que hasta ahora.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-03
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE registro_fallos SET repasada = true "
        "WHERE repasada = false AND id NOT IN ("
        "SELECT MIN(id) FROM registro_fallos WHERE repasada = false GROUP BY alumno_id, pregunta_id)"
    )
    op.create_index(
        "uq_registro_fallos_pendiente",
        "registro_fallos",
        ["alumno_id", "pregunta_id"],
        unique=True,
        postgresql_where=sa.text("repasada = false"),
        sqlite_where=sa.text("repasada = 0"),
        if_not_exists=True,
    )


def downgrade() -> None:
    # Los duplicados que se marcaron como repasados no se restauran (no aportaban nada).
    op.drop_index("uq_registro_fallos_pendiente", table_name="registro_fallos", if_exists=True)
