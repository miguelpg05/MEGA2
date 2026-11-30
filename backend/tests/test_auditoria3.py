"""Auditoría 3 (nov. 2026): IDOR, registro cerrado, contraseñas temporales,
penalización en modo examen, reportes de erratas, exportación de datos y fechas UTC."""
from models import Curso, ReportePregunta, TestIntento, Usuario, Pregunta
from routers.auth import generar_contrasena_temporal, get_password_hash
from routers.progreso_test import calcular_nota
from tests.test_api_tests import _crear_test, entorno  # noqa: F401  (fixture compartida)


def _entregar_modo(como, quien, test_id, pids, bien, mal, modo="examen"):
    """Acierta `bien` preguntas, falla `mal` y deja el resto en blanco."""
    resp = []
    for i, p in enumerate(pids):
        sel = ["A"] if i < bien else (["B"] if i < bien + mal else [])
        resp.append({"pregunta_id": p, "seleccion": sel})
    r = como(quien).post("/api/test/entregar", json={"test_plantilla_id": test_id, "modo": modo, "respuestas": resp})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------ Fase 1: IDOR

def test_no_se_pueden_meter_en_el_repaso_preguntas_de_otros_cursos(entorno):
    como, ids, Sesion = entorno
    db = Sesion()
    ajena = db.query(Pregunta).filter(Pregunta.tema_id == ids["t1"]).first().id   # T1 es del curso Auxiliar
    propia = db.query(Pregunta).filter(Pregunta.tema_id == ids["t3"]).first().id  # T3 es de Policía
    db.close()
    # «otro» solo está en Policía
    assert como("otro").post("/api/test/fallo", json={"pregunta_id": ajena}).status_code == 403
    assert como("otro").get("/api/repaso/pendientes").json() == []
    assert como("otro").post("/api/test/fallo", json={"pregunta_id": propia}).status_code == 200


def test_listado_de_tests_sin_tema_solo_muestra_los_de_sus_cursos(entorno):
    como, ids, _ = entorno
    _crear_test(como, ids, "SoloAuxiliar", ["A"])          # en T1 (Auxiliar)
    nombres_otro = [t["numero_test"] for t in como("otro").get("/api/test/listado-progreso").json()]
    nombres_alumno = [t["numero_test"] for t in como("alumno").get("/api/test/listado-progreso").json()]
    assert "SoloAuxiliar" not in nombres_otro
    assert "SoloAuxiliar" in nombres_alumno


# ------------------------------------------------------------ registro y contraseñas

def test_registro_publico_cerrado(entorno):
    como, _, _ = entorno
    r = como("jefe").post("/api/auth/registro", json={"nombre": "X", "email": "profe@academiamega.net", "password": "Segura12345"})
    assert r.status_code == 403 and "dirección" in r.json()["detail"]


def test_contrasena_temporal_generada():
    c = generar_contrasena_temporal()
    assert len(c) == 14 and c.count("-") == 2
    assert any(x.isdigit() for x in c) and any(x.isalpha() for x in c)
    assert generar_contrasena_temporal() != c


def test_superadmin_da_de_alta_profesor_y_este_cambia_la_temporal(entorno):
    como, ids, Sesion = entorno
    r = como("jefe").post("/api/admin/usuarios", json={
        "nombre": "Nueva Profe", "email": "Nueva.Profe@academiamega.net", "rol": "admin", "curso_ids": []})
    assert r.status_code == 200, r.text
    nuevo = r.json()
    assert nuevo["email"] == "nueva.profe@academiamega.net" and nuevo["contrasena_temporal"]
    # Solo el superadmin
    assert como("profe").post("/api/admin/usuarios", json={
        "nombre": "X", "email": "x@academiamega.net", "rol": "admin"}).status_code == 403
    # Duplicado
    assert como("jefe").post("/api/admin/usuarios", json={
        "nombre": "X", "email": "nueva.profe@academiamega.net", "rol": "admin"}).status_code == 400
    # Un alumno normal no recibe contraseña (entra con Google)…
    assert como("jefe").post("/api/admin/usuarios", json={
        "nombre": "Al", "email": "al@academiamega.net", "rol": "estudiante"}).status_code == 400

    ids["nueva"] = nuevo["id"]
    me = como("nueva").get("/api/auth/me").json()
    assert me["debe_cambiar_contrasena"] is True and me["tiene_contrasena"] is True

    r = como("nueva").post("/api/auth/cambiar-contrasena", json={"actual": "mala", "nueva": "OtraClave2026"})
    assert r.status_code == 400
    r = como("nueva").post("/api/auth/cambiar-contrasena", json={"actual": nuevo["contrasena_temporal"], "nueva": "corta1"})
    assert r.status_code == 400                               # política: 10 caracteres, letras y números
    r = como("nueva").post("/api/auth/cambiar-contrasena", json={"actual": nuevo["contrasena_temporal"], "nueva": "OtraClave2026"})
    assert r.status_code == 200, r.text
    assert como("nueva").get("/api/auth/me").json()["debe_cambiar_contrasena"] is False


def test_restablecer_contrasena(entorno):
    como, ids, Sesion = entorno
    db = Sesion()
    profe = db.get(Usuario, ids["profe"])
    profe.email, profe.hashed_password, profe.sesion_id = "p@academiamega.net", get_password_hash("Vieja12345x"), "abc"
    demo = Usuario(nombre="Demo", email="alumna.demo@academiamega.net", rol="estudiante",
                   hashed_password=get_password_hash("Demo123456"))
    db.add(demo); db.commit()
    ids["demo"] = demo.id
    db.close()

    r = como("jefe").post(f"/api/admin/usuarios/{ids['profe']}/contrasena-temporal")
    assert r.status_code == 200, r.text
    db = Sesion()
    profe = db.get(Usuario, ids["profe"])
    assert profe.debe_cambiar_contrasena is True and profe.sesion_id is None   # sesiones cerradas
    db.close()
    login = como("jefe").post("/api/auth/login", json={"email": "p@academiamega.net", "password": r.json()["contrasena_temporal"]})
    assert login.status_code == 200, login.text

    # Las cuentas demo/prueba siguen pudiendo tener contraseña; un alumno de Google no
    assert como("jefe").post(f"/api/admin/usuarios/{ids['demo']}/contrasena-temporal").status_code == 200
    assert como("jefe").post(f"/api/admin/usuarios/{ids['alumno']}/contrasena-temporal").status_code == 400
    assert como("jefe").post(f"/api/admin/usuarios/{ids['jefe']}/contrasena-temporal").status_code == 400
    assert como("profe").post(f"/api/admin/usuarios/{ids['jefe']}/contrasena-temporal").status_code == 403


# ------------------------------------------------------------ penalización

def test_calcular_nota_con_penalizacion():
    assert calcular_nota(6, 4, 10, 0) == 6.0
    assert calcular_nota(6, 4, 10, 0.25) == 5.0
    assert calcular_nota(6, 4, 10, 0.33) == 4.68
    assert calcular_nota(1, 9, 10, 0.33) == 0.0          # nunca negativa
    assert calcular_nota(0, 0, 0, 0.33) == 0.0


def test_examen_aplica_la_penalizacion_del_curso_y_practica_no(entorno):
    como, ids, Sesion = entorno
    test_id, pids = _crear_test(como, ids, "Penal", ["A"] * 10)
    # Solo el superadmin cambia la penalización del curso
    db = Sesion(); curso_id = db.query(Curso).filter(Curso.nombre == "Auxiliar").first().id; db.close()
    assert como("profe").put(f"/api/admin/cursos/{curso_id}", json={"nombre": "Auxiliar", "penalizacion_examen": 0.33}).status_code == 403
    r = como("jefe").put(f"/api/admin/cursos/{curso_id}", json={"nombre": "Auxiliar", "penalizacion_examen": 0.33})
    assert r.status_code == 200 and r.json()["penalizacion_examen"] == 0.33
    assert como("jefe").put(f"/api/admin/cursos/{curso_id}", json={"nombre": "Auxiliar", "penalizacion_examen": 2}).status_code == 422

    # 6 bien, 3 mal, 1 en blanco -> (6 - 0,99) / 10 × 10 = 5,01
    res = _entregar_modo(como, "alumno", test_id, pids, 6, 3, "examen")
    assert res["nota"] == 5.01 and res["nota_sin_penalizar"] == 6.0
    assert res["penalizacion"] == 0.33 and res["descuento"] == 0.99 and res["en_blanco"] == 1
    res = _entregar_modo(como, "alumno", test_id, pids, 6, 3, "practica")
    assert res["nota"] == 6.0 and res["penalizacion"] == 0.0

    db = Sesion()
    notas = [(i.modo, i.nota, i.penalizacion) for i in db.query(TestIntento).order_by(TestIntento.id).all()]
    db.close()
    assert notas == [("examen", 5.01, 0.33), ("practica", 6.0, 0.0)]


# ------------------------------------------------------------ erratas

def test_reportar_errata_y_revisarla_en_el_panel(entorno):
    como, ids, Sesion = entorno
    test_id, pids = _crear_test(como, ids, "Erratas", ["A", "A"])   # T1 (Auxiliar)
    url = f"/api/test/preguntas/{pids[0]}/reportar"

    # «otro» no está en Auxiliar
    assert como("otro").post(url, json={"tipo": "errata", "comentario": "x"}).status_code == 403
    r = como("alumno").post(url, json={"tipo": "respuesta_incorrecta", "comentario": "La correcta es la C"})
    assert r.status_code == 200
    # Repetir no duplica: actualiza el pendiente
    como("alumno").post(url, json={"tipo": "normativa_desactualizada", "comentario": "Ley 39/2015 modificada"})
    db = Sesion(); assert db.query(ReportePregunta).count() == 1; db.close()

    # Un tipo desconocido se guarda como «otro»; comentario demasiado largo -> 422
    assert como("alumno").post(f"/api/test/preguntas/{pids[1]}/reportar", json={"tipo": "<script>"}).status_code == 200
    assert como("alumno").post(url, json={"comentario": "x" * 1001}).status_code == 422

    # El profesorado del curso lo ve; un alumno no entra al panel
    lista = como("profe").get("/api/admin/reportes").json()
    assert len(lista) == 2
    rep = next(x for x in lista if x["pregunta"]["id"] == pids[0])
    assert rep["tipo"] == "normativa_desactualizada" and rep["alumno"] == "Alumno" and rep["test"] == "Erratas"
    assert next(x for x in lista if x["pregunta"]["id"] == pids[1])["tipo"] == "otro"
    assert como("alumno").get("/api/admin/reportes").status_code == 403

    # Resolver
    r = como("profe").put(f"/api/admin/reportes/{rep['id']}", json={"resuelto": True, "nota": "Corregida"})
    assert r.status_code == 200
    assert len(como("profe").get("/api/admin/reportes").json()) == 1
    resueltos = como("profe").get("/api/admin/reportes?estado=resueltos").json()
    assert resueltos[0]["nota_resolucion"] == "Corregida" and resueltos[0]["fecha_resolucion"]

    # Borrar la pregunta borra también sus reportes
    assert como("jefe").delete(f"/api/admin/preguntas/{pids[0]}").status_code == 200
    db = Sesion(); assert db.query(ReportePregunta).count() == 1; db.close()


def test_profesor_no_ve_reportes_de_otros_cursos(entorno):
    como, ids, Sesion = entorno
    db = Sesion()
    p3 = db.query(Pregunta).filter(Pregunta.tema_id == ids["t3"]).first().id   # Policía (el profe solo tiene Auxiliar)
    db.close()
    assert como("otro").post(f"/api/test/preguntas/{p3}/reportar", json={"tipo": "errata"}).status_code == 200
    assert como("profe").get("/api/admin/reportes").json() == []
    rid = como("jefe").get("/api/admin/reportes").json()[0]["id"]
    assert como("profe").put(f"/api/admin/reportes/{rid}", json={"resuelto": True}).status_code == 403


# ------------------------------------------------------------ exportación de datos (superadmin)

def test_exportar_datos_solo_superadmin(entorno):
    como, ids, _ = entorno
    test_id, pids = _crear_test(como, ids, "Export", ["A", "A"])
    _entregar_modo(como, "alumno", test_id, pids, 1, 1)
    como("alumno").post(f"/api/test/preguntas/{pids[0]}/reportar", json={"tipo": "errata"})

    assert como("alumno").get(f"/api/admin/usuarios/{ids['alumno']}/datos").status_code == 403
    assert como("profe").get(f"/api/admin/usuarios/{ids['alumno']}/datos").status_code == 403
    assert como("alumno").get("/api/auth/mis-datos").status_code == 404     # no hay descarga para el alumno
    r = como("jefe").get(f"/api/admin/usuarios/{ids['alumno']}/datos")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    datos = r.json()
    assert datos["usuario"]["email"] == "a@x" and set(datos["usuario"]["cursos"]) == {"Auxiliar", "Policía"}
    assert len(datos["intentos_de_test"]) == 1 and datos["intentos_de_test"][0]["nota"] == 5.0
    assert datos["progreso_por_tema"][0]["tema"] == "T1" and datos["progreso_por_tema"][0]["porcentaje_actual"] == 50
    assert len(datos["respuestas"]) == 2 and len(datos["reportes_de_erratas"]) == 1


# ------------------------------------------------------------ fechas con zona horaria

def test_las_fechas_salen_con_zona_utc(entorno):
    como, ids, _ = entorno
    test_id, pids = _crear_test(como, ids, "Fechas", ["A"])
    _entregar_modo(como, "alumno", test_id, pids, 1, 0)
    fila = next(t for t in como("alumno").get(f"/api/test/listado-progreso?tema_id={ids['t1']}").json()
                if t["numero_test"] == "Fechas")
    assert fila["ultimo_fecha"].endswith("+00:00")
    assert como("alumno").get("/api/test/evolucion").json()[0]["fecha"].endswith("+00:00")
