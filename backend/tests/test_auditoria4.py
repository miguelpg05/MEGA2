"""Auditoría 4 (dic. 2026): PDFs diferidos, subidas acotadas, emails normalizados,
fallos pendientes únicos, nombres de test en carrera, temas con tests huérfanos,
métricas sin N+1 y caché del ranking sin estampida."""
import io
import threading

from sqlalchemy import inspect

from models import MaterialTema, Pregunta, RegistroFallo, TestPlantilla, Usuario
from routers.auth import get_password_hash
from tests.test_api_tests import _crear_test, entorno  # noqa: F401  (fixture compartida)


# ------------------------------------------------------------ B1: PDF diferido

def test_listar_materiales_no_carga_el_pdf_y_descargar_si(entorno):
    como, ids, Sesion = entorno
    db = Sesion()
    db.add(MaterialTema(tema_id=ids["t1"], nombre_archivo="tema1.pdf", tamano_bytes=9,
                        contenido=b"%PDF-1.4 x", texto="hola"))
    db.commit()
    m = db.query(MaterialTema).first()
    # El contenido y el texto NO se cargan al consultar el material
    no_cargados = inspect(m).unloaded
    assert "contenido" in no_cargados and "texto" in no_cargados
    mid = m.id
    db.close()

    lista = como("alumno").get(f"/api/temas/{ids['t1']}/materiales").json()
    assert [x["nombre_archivo"] for x in lista] == ["tema1.pdf"]
    todos = como("alumno").get("/api/temas/materiales").json()
    assert todos[0]["tema_nombre"] == "T1"
    r = como("alumno").get(f"/api/temas/{ids['t1']}/materiales/{mid}/descargar")
    assert r.status_code == 200 and r.content == b"%PDF-1.4 x"


# ------------------------------------------------------------ B2: subidas acotadas

def test_subida_de_pdf_demasiado_grande_se_rechaza(entorno, monkeypatch):
    from routers import admin
    como, ids, _ = entorno
    monkeypatch.setattr(admin, "MAX_PDF_MB", 0)   # cualquier byte supera el tope
    r = como("jefe").post(f"/api/admin/temas/{ids['t1']}/materiales",
                          files={"archivo": ("a.pdf", io.BytesIO(b"%PDF-1.4 algo"), "application/pdf")})
    assert r.status_code == 400 and "supera" in r.json()["detail"]


def test_subida_de_pdf_normal_sigue_funcionando(entorno):
    como, ids, _ = entorno
    r = como("jefe").post(f"/api/admin/temas/{ids['t1']}/materiales",
                          files={"archivo": ("a.pdf", io.BytesIO(b"%PDF-1.4 algo"), "application/pdf")})
    assert r.status_code == 200, r.text
    assert r.json()["nombre_archivo"] == "a.pdf" and r.json()["tamano_bytes"] == 13


# ------------------------------------------------------------ B4: emails y contraseña

def test_login_sin_distinguir_mayusculas(entorno):
    como, ids, Sesion = entorno
    db = Sesion()
    profe = db.get(Usuario, ids["profe"])
    profe.email, profe.hashed_password = "profe@academiamega.net", get_password_hash("Clave12345x")
    db.commit()
    db.close()
    r = como("jefe").post("/api/auth/login", json={"email": "  Profe@AcademiaMega.net ", "password": "Clave12345x"})
    assert r.status_code == 200, r.text


def test_emails_que_solo_difieren_en_mayusculas_eligen_siempre_la_exacta(entorno):
    como, ids, Sesion = entorno
    db = Sesion()
    # Cuenta antigua con mayúsculas (registro abierto de antes) creada PRIMERO
    db.add(Usuario(nombre="Vieja", email="Dup@academiamega.net", rol="admin",
                   hashed_password=get_password_hash("ClaveVieja123")))
    db.add(Usuario(nombre="Buena", email="dup@academiamega.net", rol="admin",
                   hashed_password=get_password_hash("ClaveBuena123")))
    db.commit()
    db.close()
    r = como("jefe").post("/api/auth/login", json={"email": "DUP@academiamega.net", "password": "ClaveBuena123"})
    assert r.status_code == 200 and r.json()["nombre"] == "Buena"
    r = como("jefe").post("/api/auth/login", json={"email": "dup@academiamega.net", "password": "ClaveVieja123"})
    assert r.status_code == 400


def test_cambiar_contrasena_se_bloquea_tras_5_fallos(entorno):
    como, ids, Sesion = entorno
    db = Sesion()
    db.get(Usuario, ids["profe"]).hashed_password = get_password_hash("Clave12345x")
    db.commit()
    db.close()
    for _ in range(5):
        r = como("profe").post("/api/auth/cambiar-contrasena", json={"actual": "mala", "nueva": "OtraClave2026"})
        assert r.status_code == 400
    r = como("profe").post("/api/auth/cambiar-contrasena", json={"actual": "Clave12345x", "nueva": "OtraClave2026"})
    assert r.status_code == 429


# ------------------------------------------------------------ B8: fallo pendiente único

def test_insertar_fallo_pendiente_ignora_el_duplicado(entorno):
    from services.repaso import insertar_fallo_pendiente
    _, ids, Sesion = entorno
    db = Sesion()
    pid = db.query(Pregunta.id).first()[0]
    insertar_fallo_pendiente(db, ids["alumno"], pid)
    insertar_fallo_pendiente(db, ids["alumno"], pid)   # la otra petición «simultánea»
    db.commit()
    assert db.query(RegistroFallo).filter(RegistroFallo.alumno_id == ids["alumno"]).count() == 1
    db.close()


def test_un_solo_fallo_pendiente_por_pregunta(entorno):
    como, ids, Sesion = entorno
    test_id, pids = _crear_test(como, ids, "Repaso", ["A", "A"])
    mal = {"test_plantilla_id": test_id, "modo": "examen",
           "respuestas": [{"pregunta_id": p, "seleccion": ["B"]} for p in pids]}
    assert como("alumno").post("/api/test/fallo", json={"pregunta_id": pids[0]}).status_code == 200
    assert como("alumno").post("/api/test/entregar", json=mal).status_code == 200
    assert como("alumno").post("/api/test/entregar", json=mal).status_code == 200
    assert como("alumno").post("/api/test/fallo", json={"pregunta_id": pids[0]}).status_code == 200

    db = Sesion()
    pendientes = db.query(RegistroFallo).filter(
        RegistroFallo.alumno_id == ids["alumno"], RegistroFallo.repasada.is_(False)).all()
    assert sorted(f.pregunta_id for f in pendientes) == sorted(pids)
    db.close()

    # Tras repasarla puede volver a fallarse (el índice solo afecta a las pendientes)
    assert como("alumno").post("/api/repaso/completar", json={"pregunta_id": pids[0]}).status_code == 200
    assert como("alumno").post("/api/test/fallo", json={"pregunta_id": pids[0]}).status_code == 200
    cartas = como("alumno").get("/api/repaso/pendientes").json()
    assert sorted(c["pregunta_id"] for c in cartas) == sorted(pids)


# ------------------------------------------------------------ B9: nombre de test en carrera

def test_colision_de_nombre_de_test_da_400_y_no_500(entorno, monkeypatch):
    from routers import admin
    como, ids, _ = entorno
    assert como("jefe").post("/api/admin/tests", json={"numero_test": "Carrera", "tema_ids": [ids["t1"]]}).status_code == 200
    # Simula que la comprobación previa no lo vio (otra petición lo creó a la vez)
    monkeypatch.setattr(admin, "_validar_nombre_test", lambda db, nombre, excluir_id=None: nombre.strip())
    r = como("jefe").post("/api/admin/tests", json={"numero_test": "Carrera", "tema_ids": [ids["t2"]]})
    assert r.status_code == 400 and "Carrera" in r.json()["detail"]


# ------------------------------------------------------------ B10: tests huérfanos

def test_borrar_el_unico_tema_de_un_test_borra_el_test(entorno):
    como, ids, Sesion = entorno
    solo_t2 = como("jefe").post("/api/admin/tests", json={"numero_test": "SoloT2", "tema_ids": [ids["t2"]]}).json()
    compartido = como("jefe").post("/api/admin/tests", json={"numero_test": "T2yT1", "tema_ids": [ids["t2"], ids["t1"]]}).json()
    r = como("jefe").post("/api/admin/preguntas", json=dict(
        enunciado="¿?", opcion_a="a", opcion_b="b", opcion_c="", opcion_d="", respuesta_correcta="A",
        tema_id=ids["t2"], test_plantilla_id=solo_t2["id"]))
    assert r.status_code == 200

    assert como("jefe").delete(f"/api/admin/temas/{ids['t2']}").status_code == 200
    db = Sesion()
    assert db.get(TestPlantilla, solo_t2["id"]) is None
    queda = db.get(TestPlantilla, compartido["id"])
    assert queda is not None and queda.tema_id == ids["t1"] and queda.tema_ids == [ids["t1"]]
    assert db.query(Pregunta).filter(Pregunta.tema_id == ids["t2"]).count() == 0
    db.close()


# ------------------------------------------------------------ B11: métricas

def test_metricas_preguntas_mas_falladas(entorno):
    como, ids, _ = entorno
    test_id, pids = _crear_test(como, ids, "Metricas", ["A", "A"])
    como("alumno").post("/api/test/entregar", json={
        "test_plantilla_id": test_id, "modo": "examen",
        "respuestas": [{"pregunta_id": pids[0], "seleccion": ["B"]}, {"pregunta_id": pids[1], "seleccion": ["A"]}]})
    for quien in ("jefe", "profe"):
        top = como(quien).get("/api/admin/metricas").json()["preguntas_mas_falladas"]
        assert top == [{"pregunta_id": pids[0], "enunciado": "Metricas-0", "veces_fallada": 1}]


# ------------------------------------------------------------ B12: caché del ranking

def test_ranking_se_calcula_una_vez_con_peticiones_simultaneas(monkeypatch):
    from routers import ranking
    llamadas = []
    barrera = threading.Barrier(8)

    def lento(db, curso_id):
        llamadas.append(curso_id)
        threading.Event().wait(0.2)
        return [{"usuario_id": 1, "nombre": "A", "visible": True, "puntos": 1, "tests": 1, "posicion": 1}]

    class SesionFalsa:
        expire_on_commit = True

        def commit(self):
            pass

    monkeypatch.setattr(ranking, "_calcular_ranking", lento)
    ranking.invalidar_cache_ranking()

    def pedir():
        barrera.wait()
        ranking.calcular_ranking(SesionFalsa(), 99)

    hilos = [threading.Thread(target=pedir) for _ in range(8)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert llamadas == [99]
