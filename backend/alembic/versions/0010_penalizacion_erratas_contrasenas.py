"""Penalización en modo examen, reportes de erratas y contraseñas temporales.

- cursos.penalizacion_examen: lo que resta cada fallo en modo examen (0 = nada).
- test_intentos.nota / penalizacion: nota /10 calculada por el servidor y penalización aplicada.
- usuarios.debe_cambiar_contrasena: contraseña temporal puesta por el superadmin.
- reportes_pregunta: erratas que avisan los alumnos y revisa el profesorado.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-30
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cursos", sa.Column("penalizacion_examen", sa.Float(), nullable=False, server_default="0"))
    op.add_column("test_intentos", sa.Column("nota", sa.Float(), nullable=True))
    op.add_column("test_intentos", sa.Column("penalizacion", sa.Float(), nullable=True))
    op.add_column("usuarios", sa.Column("debe_cambiar_contrasena", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "reportes_pregunta",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pregunta_id", sa.Integer(), sa.ForeignKey("preguntas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tipo", sa.String(length=40), nullable=False),
        sa.Column("comentario", sa.String(length=1000), nullable=True),
        sa.Column("resuelto", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("fecha", sa.DateTime(), nullable=True),
        sa.Column("resuelto_por", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fecha_resolucion", sa.DateTime(), nullable=True),
        sa.Column("nota_resolucion", sa.String(length=1000), nullable=True),
    )
    op.create_index("ix_reportes_pregunta_id", "reportes_pregunta", ["id"])
    op.create_index("ix_reportes_pregunta_pregunta_id", "reportes_pregunta", ["pregunta_id"])
    op.create_index("ix_reportes_pregunta_usuario_id", "reportes_pregunta", ["usuario_id"])
    op.create_index("ix_reportes_pregunta_resuelto", "reportes_pregunta", ["resuelto"])
    op.create_index("ix_reportes_pregunta_fecha", "reportes_pregunta", ["fecha"])


def downgrade() -> None:
    op.drop_table("reportes_pregunta")
    op.drop_column("usuarios", "debe_cambiar_contrasena")
    op.drop_column("test_intentos", "penalizacion")
    op.drop_column("test_intentos", "nota")
    op.drop_column("cursos", "penalizacion_examen")
