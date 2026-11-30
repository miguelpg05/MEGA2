-- Migración 0010: penalización en modo examen, reportes de erratas y contraseñas temporales.
-- Pegar ENTERO en el SQL Editor de Neon y pulsar Run. Antes debe estar en 0009.
-- Es aditiva: no borra ni modifica datos existentes.

BEGIN;

ALTER TABLE cursos ADD COLUMN IF NOT EXISTS penalizacion_examen FLOAT DEFAULT 0 NOT NULL;
ALTER TABLE test_intentos ADD COLUMN IF NOT EXISTS nota FLOAT;
ALTER TABLE test_intentos ADD COLUMN IF NOT EXISTS penalizacion FLOAT;
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS debe_cambiar_contrasena BOOLEAN DEFAULT false NOT NULL;

CREATE TABLE IF NOT EXISTS reportes_pregunta (
    id SERIAL PRIMARY KEY,
    pregunta_id INTEGER NOT NULL REFERENCES preguntas (id) ON DELETE CASCADE,
    usuario_id INTEGER REFERENCES usuarios (id) ON DELETE SET NULL,
    tipo VARCHAR(40) NOT NULL,
    comentario VARCHAR(1000),
    resuelto BOOLEAN DEFAULT false NOT NULL,
    fecha TIMESTAMP WITHOUT TIME ZONE,
    resuelto_por INTEGER REFERENCES usuarios (id) ON DELETE SET NULL,
    fecha_resolucion TIMESTAMP WITHOUT TIME ZONE,
    nota_resolucion VARCHAR(1000)
);
CREATE INDEX IF NOT EXISTS ix_reportes_pregunta_id ON reportes_pregunta (id);
CREATE INDEX IF NOT EXISTS ix_reportes_pregunta_pregunta_id ON reportes_pregunta (pregunta_id);
CREATE INDEX IF NOT EXISTS ix_reportes_pregunta_usuario_id ON reportes_pregunta (usuario_id);
CREATE INDEX IF NOT EXISTS ix_reportes_pregunta_resuelto ON reportes_pregunta (resuelto);
CREATE INDEX IF NOT EXISTS ix_reportes_pregunta_fecha ON reportes_pregunta (fecha);

UPDATE alembic_version SET version_num='0010' WHERE alembic_version.version_num = '0009';

COMMIT;

-- Comprobación: debe salir 0010
SELECT version_num FROM alembic_version;
