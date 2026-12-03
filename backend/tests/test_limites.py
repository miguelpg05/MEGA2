"""Límites de peticiones: login (por IP y por cuenta) e IA (por usuario)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
from main import app


@pytest.fixture(autouse=True)
def bd_vacia():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models.Base.metadata.create_all(bind=engine)
    Sesion = sessionmaker(bind=engine)

    def get_db_test():
        db = Sesion()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[models.get_db] = get_db_test
    yield
    app.dependency_overrides.clear()


def test_login_bloquea_cuenta_tras_5_fallos():
    cliente = TestClient(app)
    for _ in range(5):
        r = cliente.post("/api/auth/login", json={"email": "nadie@academiamega.net", "password": "mala"})
        assert r.status_code == 400
    r = cliente.post("/api/auth/login", json={"email": "nadie@academiamega.net", "password": "mala"})
    assert r.status_code == 429 and "15 minutos" in r.json()["detail"]
    # Otra cuenta desde la misma IP no está bloqueada por esa
    r = cliente.post("/api/auth/login", json={"email": "otra@academiamega.net", "password": "mala"})
    assert r.status_code != 429


def test_login_limite_por_ip():
    from services import limites
    cliente = TestClient(app)
    codigos = [cliente.post("/api/auth/login", json={"email": f"u{i}@academiamega.net", "password": "x"}).status_code
               for i in range(25)]
    assert 429 in codigos and codigos.index(429) == 20  # LIMITE_LOGIN = 20/minute
    assert limites.LIMITE_LOGIN == "20/minute"


class _Peticion:
    def __init__(self, cabeceras, host="10.0.0.1"):
        self.headers = {k.lower(): v for k, v in cabeceras.items()}
        self.client = type("C", (), {"host": host})()


def test_ip_cliente_no_se_falsifica_con_x_forwarded_for():
    from services.limites import ip_cliente
    # El cliente manda su propio X-Forwarded-For; el proxy de Render añade la IP real al final
    assert ip_cliente(_Peticion({"X-Forwarded-For": "1.1.1.1, 9.9.9.9"})) == "9.9.9.9"
    assert ip_cliente(_Peticion({"X-Forwarded-For": "9.9.9.9"})) == "9.9.9.9"
    # true-client-ip ya no se tiene en cuenta (lo podía escribir el cliente)
    assert ip_cliente(_Peticion({"True-Client-IP": "1.1.1.1", "X-Forwarded-For": "9.9.9.9"})) == "9.9.9.9"
    # Cloudflare sobrescribe cf-connecting-ip: es la fuente preferida
    assert ip_cliente(_Peticion({"CF-Connecting-IP": "8.8.8.8", "X-Forwarded-For": "1.1.1.1, 9.9.9.9"})) == "8.8.8.8"
    assert ip_cliente(_Peticion({})) == "10.0.0.1"


def test_bloqueo_por_cuenta_no_acumula_memoria():
    from services.limites import IntentosFallidos
    intentos = IntentosFallidos()
    for i in range(1000):
        assert not intentos.bloqueada(f"inventado{i}@academiamega.net")
    assert len(intentos._fallos) == 0  # consultar no crea entradas

    intentos.MAX_CLAVES = 50
    intentos.ventana = -1  # todo queda caducado al instante: las claves viejas se purgan
    for i in range(200):
        intentos.registrar_fallo(f"x{i}@academiamega.net")
    assert len(intentos._fallos) <= 51


def test_ia_limite_por_usuario():
    from services.limites import clave_usuario
    from jose import jwt

    class Peticion:
        def __init__(self, auth):
            self.headers = {"authorization": auth} if auth else {}
            self.client = type("C", (), {"host": "1.2.3.4"})()

    token = jwt.encode({"sub": "42"}, "x" * 40, algorithm="HS256")
    assert clave_usuario(Peticion(f"Bearer {token}")) == "usuario:42"
    assert clave_usuario(Peticion(None)) == "ip:1.2.3.4"
