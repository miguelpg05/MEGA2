-- Migración 0011: un único fallo PENDIENTE por alumno y pregunta (mazo de repaso).
-- Pegar ENTERO en el SQL Editor de Neon y pulsar Run. Antes debe estar en 0010.
-- Modifica datos: marca como repasados los fallos pendientes DUPLICADOS (deja uno,
-- el más antiguo, por alumno y pregunta). El mazo no cambia: ya mostraba una carta
-- por pregunta.

BEGIN;

-- Running upgrade 0010 -> 0011

UPDATE registro_fallos SET repasada = true
WHERE repasada = false AND id NOT IN (
    SELECT MIN(id) FROM registro_fallos WHERE repasada = false GROUP BY alumno_id, pregunta_id
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_registro_fallos_pendiente
    ON registro_fallos (alumno_id, pregunta_id) WHERE repasada = false;

UPDATE alembic_version SET version_num='0011' WHERE alembic_version.version_num = '0010';

COMMIT;

-- Comprobación: debe salir 0011
SELECT version_num FROM alembic_version;
