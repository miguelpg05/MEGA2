# CLAUDE.md — Plataforma Academia MEGA

Guía de trabajo para Claude Code sobre esta plataforma SaaS educativa (preparación de oposiciones) de Academia MEGA.

---

## 1. Qué es este proyecto

SaaS didáctico para una academia. Los alumnos hacen tests por temas (Modo Práctica o Modo Examen) o personalizados, reciben repaso automático de sus fallos (flashcards), resúmenes generados por IA, y compiten en un ranking. Un alumno puede estar matriculado en varios cursos. Uso previsto: **~200 alumnos concurrentes** de una única academia.

- **Frontend**: React 19 + Vite 7 + Tailwind 4 + React Router 7 → desplegado en **Vercel**.
- **Backend**: FastAPI + SQLAlchemy → desplegado en **Render**.
- **Base de datos**: PostgreSQL en **Neon**.
- **IA**: capa intercambiable (`services/ia.py`, `generar_texto()`), seleccionable con `IA_PROVIDER`: **Groq** (GPT-OSS 120B, por defecto) o **Gemini**. Genera resúmenes de estudio (la función de esquemas/mapas mentales se eliminó en sept. 2026). **Solo con material real** (PDFs de los temas, un PDF concreto o texto pegado): sin PDF con texto devuelve 400, para no inventar datos. El texto se limita a `IA_TOPE_CARACTERES` (10.000 por defecto, por el límite de 8.000 tokens/min del plan gratuito de Groq) repartido entre los PDFs y con fragmentos de todo el documento (`services/pdf.recortar_repartido`). El frontend lo muestra con `components/ApuntesMarkdown.jsx` (react-markdown + remark-gfm, secciones numeradas, tablas, citas de artículos y tarjeta «Claves para recordar»).
- **Auth**: dos vías, ambas restringidas a `@academiamega.net`: **email+contraseña** (registro/login) y **Google** (OAuth2 con selector de cuenta forzado `prompt=select_account`; el backend valida el `access_token` contra `tokeninfo` comprobando `aud`/`azp` = nuestro client_id). La sesión se gestiona con un JWT propio + `sesion_id` (sesión única por usuario). En el front, la sesión se valida contra `/api/auth/me` vía `AuthContext`. El rol se promociona según `ADMIN_EMAILS`/`PROFESOR_EMAILS`.
- **Repo**: `https://github.com/miguelpg05/WebMEGA.git` (rama principal `main`).

---

## 2. Estructura del repositorio

```
backend/
  main.py                 # App FastAPI, CORS, seed de arranque, endpoints IA/ranking/repaso
  models.py               # Modelos SQLAlchemy + engine + create_all
  schemas.py              # Esquemas Pydantic
  routers/
    auth.py               # Login Google, /me, logout, sesión única, roles (require_staff/require_admin)
    progreso.py           # Progreso por tema y guardado de resultados
    progreso_test.py      # Tests desde plantillas, test personalizado (/api/test/personalizado) + histórico de intentos
    temas.py              # Temas visibles del usuario (con nº de preguntas) y sus materiales
    admin.py              # Panel admin: CRUD temas/tests/preguntas, importación, métricas, roles, ranking
  seed.py                 # Datos demo (idempotente); se ejecuta a mano, no en el arranque
  alembic/                # Migraciones 0001–0011 (0006: tests multi-tema; 0007: sincronización Access; 0008: índice registro_fallos; 0009: RGPD, índices y texto de PDFs; 0010: penalización, erratas y contraseñas temporales; 0011: fallo pendiente único)
  inyectar_preguntas.py   # Script para cargar preguntas desde preguntas.xlsx
  services/               # preguntas.py, tests_util.py (nombres/orden de tests), pdf.py, ia.py, rgpd.py (privacidad, exportación y supresión de datos), academia.py (nombre, dominio y URL del frontend por entorno)
  requirements.txt
frontend/
  src/
    config.js             # API_BASE_URL y GOOGLE_CLIENT_ID (leen de import.meta.env)
    api.js                # apiFetch: añade Bearer y gestiona 401 (sesión en otro dispositivo)
    pages/                # Auth, Dashboard, Test, TestListado, PersonalizarTest, Repaso, MaterialTema, Admin, Privacidad (borrador), NoEncontrada (404)
    components/           # RankingClase, ResumenIA, SelectorCurso, GraficoEvolucion, Estado, MiCuenta, AvisoPrivacidad, EnlacePrivacidad,
                          # CambiarContrasena, ReportarErrata, ErratasPanel
    utils/monitorizacion.js # Sentry del navegador (solo con VITE_SENTRY_DSN; se carga aparte)
    utils/cursos.js       # Agrupar temas por curso y recordar el curso activo
    utils/titulo.js       # useTituloPagina: «Pantalla · Academia MEGA» en la pestaña
    utils/cargaDiferida.js # React.lazy que recarga 1 vez si falta un chunk tras un despliegue
  public/                 # favicon.ico, logo-32/192/512.png, apple-touch-icon.png (logo de la academia)
    auth/AuthContext.jsx  # Valida la sesión con /me y expone el usuario+rol
  index.html              # Incluye el script de Google Identity Services
```

---

## 3. Comandos

**Backend** (desde `backend/`, con el venv activo):
```bash
pip install -r requirements-dev.txt   # producción + pytest (en Render: requirements.txt)
alembic upgrade head             # crea/actualiza el esquema (BD nueva)
# alembic stamp head             # BD YA existente (prod): márcala como migrada, NO crees tablas
python seed.py                   # carga datos demo (temas, preguntas, tests 001-100) — idempotente
uvicorn main:app --reload        # desarrollo local (http://127.0.0.1:8000)
python -m pytest -q              # tests

# Al cambiar models.py, genera una migración nueva:
alembic revision --autogenerate -m "descripcion del cambio"
```

**Frontend** (desde `frontend/`):
```bash
npm install
npm run dev                      # http://localhost:5173
npm run build                    # build de producción
npm run lint
```

> En Windows la shell principal es PowerShell. Para arrancar servidores en Claude Code usa el preview/browser, no procesos en background sin control.

---

## 4. Variables de entorno (NUNCA hardcodear secretos)

**Backend** (`backend/.env` en local; en Render como Environment):
- `DATABASE_URL` — cadena Postgres de Neon. **Usar el host con `-pooler`** (connection pooling) para soportar concurrencia.
- `SECRET_KEY` — clave aleatoria de **al menos 32 caracteres** para firmar JWT. **Obligatoria**: sin ella (o con la de ejemplo) el backend no arranca (`routers/auth.cargar_secret_key`). En Render: Environment → Generate.
- `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` — opcionales (10/10). El engine usa `pool_pre_ping` y `pool_recycle=300` porque Neon corta las conexiones al suspenderse (`models.opciones_engine`).
- `IA_PROVIDER` — `groq` (por defecto) o `gemini`. Groq es gratis y con límites más altos.
- `GROQ_API_KEY` / `GROQ_MODEL` — clave de Groq (console.groq.com) y modelo (`openai/gpt-oss-120b`; si `GROQ_MODEL` apunta a un modelo retirado se usa este). Groq retira modelos a menudo: revisar https://console.groq.com/docs/deprecations.
- `GEMINI_API_KEY` / `GEMINI_MODEL` — solo si `IA_PROVIDER=gemini`.
- `GOOGLE_CLIENT_ID` — client ID de Google OAuth.
- `GOOGLE_HOSTED_DOMAIN` — `academiamega.net`.
- `ADMIN_EMAILS` — emails (separados por comas) que se promocionan a **`superadmin`** al iniciar sesión. **Bootstrap del primer jefe**: pon tu email aquí.
- `PROFESOR_EMAILS` — emails que se promocionan a **`admin`** (profesor: solo sus cursos asignados).
- `CUENTAS_PRUEBA_EMAILS` — alumnos de prueba que pueden entrar con contraseña (por defecto `estudiante@academiamega.net`).
- `LIMITE_LOGIN` / `LIMITE_REGISTRO` / `LIMITE_GOOGLE` / `LIMITE_IA` — opcionales, formato slowapi (por defecto `20/minute`, `5/minute`, `30/minute`, `5/minute;40/day`). `LIMITES_ACTIVOS=0` los desactiva. Ver `services/limites.py`.
- `CABECERA_IP_CLIENTE` / `PROXIES_CONFIABLES` — de dónde sale la IP para esos límites (por defecto `cf-connecting-ip`, que Cloudflare sobrescribe, y 1 proxy: se toma la última entrada de `X-Forwarded-For`, no la primera, que la puede escribir el cliente).
- `SENTRY_DSN` — opcional; si se define, activa la monitorización de errores con Sentry.
- `CORS_ORIGENES_EXTRA` — orígenes extra permitidos (comas). Por defecto solo `https://mega-2-rho.vercel.app` y `localhost:5173`: **las URLs de preview de Vercel ya no pueden llamar a la API**.
- `VERSION_PRIVACIDAD` — versión vigente de la política (por defecto `2026-11`). Cambiarla obliga a todos a aceptarla de nuevo.
- `MAX_PDF_MB` — tamaño máximo por PDF (10). Las peticiones mayores de `MAX_PDF_MB`+2 MB se rechazan con 413.
- `APP_NAME` / `ALLOWED_EMAIL_DOMAIN` (o `GOOGLE_HOSTED_DOMAIN`) / `FRONTEND_URL` — datos de la academia, centralizados en `services/academia.py` (por defecto Academia MEGA, `academiamega.net`, `https://mega-2-rho.vercel.app`).
- `REGISTRO_ABIERTO` — `0` por defecto: `/api/auth/registro` devuelve 403 (ver 5e).

**Frontend** (`frontend/.env`; en Vercel como Environment Variables):
- `VITE_API_URL` — URL del backend en Render.
- `VITE_GOOGLE_CLIENT_ID`
- `VITE_URL_PRIVACIDAD` — opcional: URL de la política de privacidad publicada por la academia (si no, `/privacidad`).
- `VITE_APP_NAME` / `VITE_ALLOWED_DOMAIN` — nombre y dominio que muestra la interfaz (deben coincidir con los del backend).
- `VITE_SENTRY_DSN` / `VITE_ENTORNO` — opcional: errores del navegador a Sentry (sin datos personales; solo el id numérico del usuario).

Existen `.env.example` en ambas carpetas: manténlos actualizados cuando añadas variables.

---

## 5. Los 4 objetivos y su estado actual

| Objetivo | Estado | Notas |
|---|---|---|
| **Responsive** | 🟡 Parcial | `viewport` OK y hay breakpoints `md:`/`lg:` en Dashboard. Falta auditar TestListado y el botón de Google (ancho fijo `336`). |
| **Sesión única por usuario** | 🟢 Implementado | Columna `usuarios.sesion_id` + claim `sid` en el JWT; cada login regenera el `sesion_id` e invalida el resto. El front detecta el 401 y redirige con aviso. |
| **Login Google solo @academiamega.net** | 🟢 Implementado (+ email/contraseña) | Google: OAuth2 con `prompt=select_account` (sin auto-login) + `hosted_domain`; backend valida el `access_token` con `tokeninfo`. Coexiste con email+contraseña (también restringido al dominio). Requiere `GOOGLE_CLIENT_ID` en ambos lados. |
| **Soportar 200 concurrentes** | 🟢 Probado | Prueba de carga (nov. 2026, 1 proceso): 200 alumnos abriendo el inicio a la vez → 0 errores, p50 ≈ 3 s; 200 entregas de examen → 0 errores, p50 ≈ 2,3 s. Render de pago (0,5 CPU). Más CPU/workers lo bajaría. |

---

## 5b. Roles y alcance por curso

Todo el temario cuelga de un **`Curso`**. La tabla intermedia `usuario_cursos` (muchos a muchos) vincula usuarios y cursos.

| Rol | Pensado para | Alcance |
|---|---|---|
| `superadmin` | Jefes de la academia | **Todos** los cursos. Único que gestiona cursos, usuarios y roles |
| `admin` | Profesores | Solo los cursos **asignados**: puede añadir/editar/borrar temario y tests de esos cursos |
| `estudiante` | Alumnos | Solo los cursos en los que está **matriculado** |

- Dependencias en `routers/auth.py`: `require_gestor` (admin+superadmin) y `require_superadmin`.
- El alcance se comprueba con `verificar_acceso_curso(usuario, curso_id)` y `cursos_permitidos_ids(usuario)` (devuelve `None` = todos).
- **Al añadir un endpoint de gestión**, valida SIEMPRE el curso implicado (para tests/preguntas, resuélvelo a través de su `tema.curso_id`).

## 5c. Tests: nombres, temas y modalidades

- **Nombre del test** (`test_plantillas.numero_test`): admite cualquier texto ("001", "Simulacro 3"). Se normaliza con `services/tests_util.normalizar_nombre_test` (un número puro conserva el formato "001") y es único. Los listados usan orden natural (`clave_orden_natural`).
- **Varios temas por test**: tabla `test_plantilla_temas`. `tema_id` sigue siendo el tema *principal* (por defecto para las preguntas nuevas); usa `TestPlantilla.tema_ids` para obtener todos. Cada pregunta pertenece a uno de los temas del test. Un profesor solo cambia las asignaciones de temas de sus cursos; no puede borrar un test compartido con otros cursos.
- **Modalidades** (frontend `pages/Test.jsx`, scroll vertical continuo): *Práctica* corrige al marcar (varias correctas → botón Comprobar) y guarda con "Finalizar y guardar nota"; *Examen* no muestra correcciones hasta entregar, entonces muestra nota /10 + corrección completa y guarda automáticamente. Las no respondidas cuentan como fallo. **Entrega**: el front solo envía las opciones marcadas (letras) a `POST /api/test/entregar`; el servidor corrige y guarda en UNA transacción intento + respuestas (progreso) + fallos (repaso, sin duplicar pendientes). `/api/test/generar` comprueba que el test sea de un curso del alumno. **Salir a medias**: `Test.jsx` pide confirmación al pulsar «Salir» con el test empezado o con la nota sin guardar, y avisa al recargar/cerrar la pestaña (`beforeunload`). Se retiraron `/api/ranking/guardar`, `/api/progreso/guardar-resultados` y `/api/test/registrar-intento` (se fiaban de lo que mandaba el navegador). Si el guardado falla, la pantalla lo dice y permite reintentar (`apiFetch(..., { reintentar: false })` para no duplicar). **Tiempo**: Práctica no muestra reloj; Examen muestra un cronómetro ascendente (tiempo transcurrido, y «Tiempo empleado» en el resultado). Solo un test personalizado con tiempo elegido usa cuenta atrás y se entrega solo al agotarse (la antigua cuenta atrás fija de 2 min del banco se eliminó en nov. 2026).
- **Personaliza tu test** (`/personalizar`): temas de un curso + nº de preguntas (máx. 200) + tiempo (o sin límite; si hay límite, al agotarse se entrega solo) + modalidad. Cuenta para progreso, repaso y evolución (no para el ranking). `test_intentos` guarda `total_preguntas`, `modo` y `personalizado` (sin plantilla).
- **Ranking por curso** (`routers/ranking.py`, `GET /api/ranking/clase?curso_id=…`, requiere sesión y acceso al curso): puntos = suma del **mejor % de aciertos de cada test del banco** del curso (0-100 por test); los personalizados no cuentan y solo aparecen alumnos (rol `estudiante`). Se calcula al vuelo desde `test_intentos` (la tabla `puntuaciones` ya no se usa). El alumno ve el top 5 y su puesto (`components/RankingClase.jsx`); el profesorado ve la lista completa (`completo=true`) en la pestaña Ranking del panel.
- **Progreso por tema** (`routers/progreso.py`): % de aciertos según la **última respuesta a cada pregunta** (sube al corregir un fallo). `GET /api/progreso/temas` devuelve todos los temas en una petición (`{tema_id: indicador}`; sin respuestas = no aparece = 0 %); el inicio usa solo esta.
- **Privacidad del ranking**: los alumnos ven a los compañeros como «Nombre I.» (`nombre_corto`) y no ven a quien tenga `usuarios.mostrar_en_ranking = false` (se oculta desde «Mi cuenta», `PUT /api/auth/ranking`). El staff (`completo=true`) ve nombres completos y quién está oculto. El ranking se cachea 60 s por curso en memoria (`invalidar_cache_ranking`); si hubiera varias instancias, cada una tendría su caché.
- **Penalización en Modo Examen** (`cursos.penalizacion_examen`, 0 / 0,25 / 0,33…; la cambia el superadmin en la pestaña Cursos): la nota la calcula `/api/test/entregar` (`calcular_nota`: (aciertos − fallos × penalización) / total × 10, mínimo 0; las en blanco no restan) y se guarda en `test_intentos.nota`/`penalizacion`. Test.jsx muestra el desglose. Práctica no penaliza. Si un test mezcla cursos, manda el curso con más preguntas. **El ranking no cambia** (sigue con % de aciertos).
- **Erratas** (`reportes_pregunta`): el alumno pulsa «⚑ Reportar un error en esta pregunta» (`POST /api/test/preguntas/{id}/reportar`, solo preguntas de sus cursos, máx. 30/día, un pendiente por alumno y pregunta). El profesorado los ve y resuelve en la pestaña «Erratas» del panel (`GET/PUT /api/admin/reportes`, por curso). Borrar una pregunta borra sus reportes (`_borrar_rastro_de_preguntas`).
- **Repaso** (`/api/repaso/pendientes`): una carta por pregunta (con `veces` = fallos pendientes) en una sola consulta; `/api/repaso/completar` recibe `pregunta_id` y marca todos sus fallos pendientes.
- **Varios cursos**: el Dashboard muestra pestañas de curso si el alumno tiene más de uno (se recuerda el último en `localStorage`).
- **Driver de BD**: `models.normalizar_url_bd` fuerza `postgresql+psycopg2://` porque SQLAlchemy 2.1 usa psycopg 3 por defecto y no está instalado.

## 5d. Alumnos y matrículas desde el Access de la academia

- **Login de alumnos**: solo con Google (`@academiamega.net`). `/api/auth/registro` y el login con contraseña quedan para profesores y administradores (los alumnos reciben 403). Excepciones: cuentas de demo `*.demo@academiamega.net` y las cuentas de prueba de `CUENTAS_PRUEBA_EMAILS` (por defecto `estudiante@academiamega.net`).
- **Sincronización** (`routers/access.py`, solo superadmin, pestaña «Alumnos (Access)» del panel): se sube la exportación del Access (.xlsx o .csv con Id, DNI, Nombre, Apellidos, Cursos; varios cursos en la misma celda separados por «;»). **Correo**: si no hay columna «Correo» (o viene vacía) se calcula con `access_sync.correo_desde_access`, réplica exacta del control calculado del Access: `Minús([Nombre])` sin espacios, á/é/í/ó/ú → vocal, ñ → ny, + `[Id]` + `@academiamega.net` (Ana, 6351 → ana6351@academiamega.net). `[Nombre]` es solo el nombre de pila; los apellidos van aparte. Si el resultado tiene caracteres raros (ü, à, apóstrofo…) la fila se marca como error. Primero `aplicar=false` (vista previa) y luego `aplicar=true`. La lógica pura está en `services/access_sync.py` (cubierta por `tests/test_access_sync.py`).
- **Tablas**: `matriculas_access` (correo → curso, existe aunque el alumno no haya entrado nunca) y `sincronizaciones_access` (histórico). `usuarios.gestionado_access` marca a los alumnos cuyos cursos controla el Access.
- **Reglas**: el Access manda (bajas de curso incluidas; quien desaparece se queda sin cursos pero conserva cuenta e historial). Un alumno con alguna fila errónea conserva además sus cursos anteriores. Profesores/admins y alumnos ajenos al Access (demo) nunca se tocan. El DNI no se guarda.
- **Al iniciar sesión con Google** `services/matriculas.aplicar_matriculas_usuario` asigna los cursos y el nombre del Access.
- **Nombres de curso**: se comparan sin tildes ni mayúsculas; deben coincidir con los de la plataforma (si en el futuro no coinciden, añadir una tabla de equivalencias).

## 5e. RGPD y seguridad (nov. 2026)

- **Aceptación de la política**: `/api/auth/me` devuelve `debe_aceptar_privacidad`; el front muestra `AvisoPrivacidad` (bloqueante) hasta `POST /api/auth/privacidad/aceptar`, que guarda fecha y `VERSION_PRIVACIDAD`. `pages/Privacidad.jsx` es un **borrador** con datos entre corchetes: la academia debe revisarlo con su asesor legal.
- **Acceso/portabilidad**: el alumno no descarga nada; lo pide a secretaría y el **superadmin** descarga el JSON desde Usuarios → «⬇ Datos» (`GET /api/admin/usuarios/{id}/datos`, `services/rgpd.exportar_datos`: perfil, matrículas, progreso por tema, intentos con nota, respuestas, fallos, erratas y uso de IA).
- **Supresión**: solo el superadmin, `DELETE /api/admin/usuarios/{id}?confirmar_email=…` (hay que escribir el correo; no puede borrarse a sí mismo ni al último superadmin). Borra respuestas, fallos, intentos, uso de IA, matrículas del Access y el usuario (`services/rgpd.suprimir_usuario`). Si el alumno sigue en el Access, se le volverá a matricular al entrar.
- **Conexiones a BD**: `get_current_user` hace `commit` al terminar (`_liberar_conexion`) para no retener la conexión mientras espera el endpoint; sin esto, con 200 usuarios a la vez el pool se agotaba (errores 500). No quitarlo.
- **Cabeceras y límites** (`main.py`): HSTS, nosniff, `X-Frame-Options: DENY`, `Referrer-Policy`; 413 por tamaño; CORS cerrado (`allow_credentials=False`, sin regex); `exigir_tls` añade `sslmode=require` a BD remotas. Los esquemas Pydantic limitan longitudes. Los PDF se validan por cabecera `%PDF` y se sirven siempre como `application/pdf`.
- **Texto de los PDF**: `materiales_tema.texto` se extrae al subir (o la primera vez que se resume) y se reutiliza; `""` = PDF escaneado sin texto.
- **Registro cerrado y contraseñas temporales (nov. 2026)**: `/api/auth/registro` está cerrado (`REGISTRO_ABIERTO=0`) porque no verifica el buzón y cualquiera podía registrar antes que él el correo de un profesor de `PROFESOR_EMAILS`. El superadmin da de alta al profesorado (`POST /api/admin/usuarios`) o genera una contraseña temporal (`POST /api/admin/usuarios/{id}/contrasena-temporal`, cierra sus sesiones); se muestra UNA vez. `usuarios.debe_cambiar_contrasena` obliga a cambiarla al entrar (`CambiarContrasena.jsx`, `POST /api/auth/cambiar-contrasena`). Política: 10 caracteres con letras y números (`validar_contrasena`). Los alumnos siguen solo con Google; las cuentas demo y de `CUENTAS_PRUEBA_EMAILS` siguen funcionando con contraseña.
- **Fechas**: `models.DateTime` es un `TypeDecorator` que guarda UTC sin zona (como siempre, sin migración) y la devuelve con zona UTC, así el JSON lleva `+00:00` y el navegador la pasa bien a hora de España. Usar `models.ahora_utc()`, nunca `datetime.utcnow()`.
- **IDOR corregidos (auditoría 3)**: `POST /api/test/fallo` comprueba que la pregunta sea de un curso del alumno (antes permitía leer preguntas ajenas vía el repaso) y `/api/test/listado-progreso` sin `tema_id` solo lista tests de sus cursos.
- **Inicio (UX)**: en el móvil, barra inferior Estudiar / Repaso / Clase (una sección cada vez); en escritorio se ve todo, separando «Tu progreso personal · solo lo ves tú» y «Competición de la clase». Los temas se muestran como tarjetas (2 columnas en escritorio), como antes.

## 6. Convenciones de código

- **Idioma**: dominio y nombres de negocio en español (`Usuario`, `Pregunta`, `sesion_id`). Mantén la coherencia.
- **Auth en el backend**: toda ruta protegida usa `Depends(get_current_user)` (en `routers/auth.py`). El `alumno_id` **nunca** viaja desde el cliente: se deriva del token. Respeta esto en endpoints nuevos.
- **Auth en el frontend**: usa siempre `apiFetch` (de `src/api.js`), nunca `fetch` directo, para que se añada el Bearer y se gestione el 401.
- **Config del frontend**: URLs y client IDs salen de `src/config.js` (leen `import.meta.env`). No hardcodear URLs de producción en componentes.
- **Migraciones**: el esquema lo gestiona **Alembic** (`backend/alembic/`). Al tocar `models.py`, genera una migración con `alembic revision --autogenerate -m "..."` y revísala antes de aplicar. No reintroducir `create_all` ni `ALTER TABLE` en el arranque.
- **Datos demo**: en `seed.py` (script idempotente), nunca en el arranque de la app.

---

## 7. Deuda técnica y trampas conocidas (leer antes de tocar)

**✅ Ya resueltos:**
- **Gestión / panel de administración**: roles `alumno`/`profesor`/`admin` (`usuarios.rol`), panel en `/admin` (solo staff) con CRUD de temas/tests/preguntas, importación CSV/XLSX, gestión de roles (solo admin) y limpieza del ranking demo. Métricas: alumnos activos (7d), progreso por tema, preguntas más falladas y uso de IA. Sentry opcional (`SENTRY_DSN`) y registro de uso de Gemini (`ia_llamadas`).
- **Acceso email+contraseña y Google** (OAuth2 con selector de cuenta forzado): ambas vías restringidas a `@academiamega.net`. El email+contraseña permite entrar a profesores y admins sin depender de una cuenta de Google real — útil porque el 2FA obligatorio del Workspace bloqueaba la cuenta de admin. El registro público se cerró (nov. 2026): las cuentas las crea el superadmin con contraseña temporal.
- **`respuesta_correcta`**: guarda las letras correctas ordenadas y sin separador (`"A"` o, con varias correctas, `"AC"`). La traducción letras↔texto vive en un único sitio, `services/preguntas.py` (`letras_correctas`/`textos_correctos`/`normalizar_respuesta`), usado por el panel, `main.py` (repaso) y `routers/progreso_test.py`. Tolera datos antiguos (una letra o el texto completo). Cubierto por tests. En el test del alumno una pregunta con varias correctas se acierta solo si el conjunto marcado coincide exactamente.
- **Carga diferida**: `Test`, `Admin` (en `App.jsx`) y `ResumenIA` (en `Dashboard.jsx`) se cargan con `cargaDiferida` + `Suspense`; el bundle inicial pasó de ~509 KB a ~280 KB.
- **Motivo de cierre de sesión**: los 401 llevan la cabecera `X-Motivo-Sesion` (`caducada` | `otro_dispositivo` | `cerrada`, expuesta en CORS); `api.js` redirige a `/login?motivo=sesion_…` y `Auth.jsx` muestra el aviso correspondiente.
- **Importar preguntas** (pestaña Tests del panel, `POST /api/admin/preguntas/importar`; lógica pura en `services/importar_preguntas.py`, cubierta por `tests/test_importar_preguntas.py`): Excel (.xlsx, lee la hoja «Preguntas» si existe) o CSV con «,» «;» o tabulador en UTF-8 o Windows-1252 (el «Guardar como CSV» del Excel en español). Encabezados flexibles («Opción A», «Correcta»…). Las filas con errores (respuesta vacía o que no sea A-D / texto de una opción, opción correcta vacía, tema inexistente o sin acceso) NO se importan y se devuelven como «Fila N: motivo». Las preguntas cuyo enunciado ya existe en ese test (sin distinguir mayúsculas/espacios) se omiten: reimportar no duplica. `GET /api/admin/preguntas/plantilla` da un Excel con hojas «Preguntas», «Temas» (ID de los temas accesibles) e «Instrucciones».
- **Personaliza tu test por bloques**: los temas se agrupan por `tema.bloque` (si alguno lo tiene) con «Elegir todo el bloque»; «Todo el temario» marca todos.
- **Pantalla en blanco**: `components/ErrorBoundary.jsx` envuelve la app y cada ruta (se reinicia al cambiar de página) y `pages/NoEncontrada.jsx` es la ruta `*` (404).
- **`main.py` sobrecargado**: el seed se movió a `seed.py` (script idempotente, sin usuarios de ranking falsos), los modelos Pydantic a `schemas.py`, y `@app.on_event` → `lifespan`.
- **Esquema con Alembic**: `Base.metadata.create_all` y los `ALTER TABLE` de arranque se retiraron. Ver carpeta `alembic/`.
- **Tests + CI**: `backend/tests/` con pytest y `.github/workflows/ci.yml` (pytest + lint/build del front).
- **Artefactos versionados**: `venv/`, `*.db`, `__pycache__/`, `.env` ya en `.gitignore` (no estaban trackeados).

**⚠️ Trampas aprendidas (leer si algo "no conecta"):**
- **`alembic stamp head` NO aplica las migraciones**, solo las marca como aplicadas. Sobre una BD ya existente hay que hacer `alembic stamp 0001` y luego `alembic upgrade head`. Si te saltas esto, faltan columnas (nos pasó con `usuarios.rol`) y **toda consulta a esa tabla peta**. Verifica con:
  `SELECT column_name FROM information_schema.columns WHERE table_name='usuarios';`
- **Un "Failed to fetch" en el navegador casi nunca es CORS ni red**: puede ser un 500 del backend. Ya está mitigado (los 500 llevan cabeceras CORS), pero para diagnosticar: prueba un endpoint **sin BD** (`/api/test-cors`), otro **con BD** (p. ej. `/api/auth/me` con sesión) y otro de la tabla sospechosa. El que falle te señala la causa.
- **Borrar preguntas/tests/temas ya respondidos**: `respuestas_alumnos` y `registro_fallos` apuntan a `preguntas` sin `ON DELETE CASCADE`. Por eso `admin.py` borra antes ese rastro (`_borrar_rastro_de_preguntas`). Cualquier endpoint nuevo que borre preguntas debe hacer lo mismo o la BD devolverá un 500.
- **Ojo con los servicios duplicados**: existieron a la vez un Render/Vercel antiguos (`backend-academia-kxx5`, `web-mega-flax`) y los buenos (`mega2-mi1o`, `mega-2-rho`). Confirma siempre a qué URL apunta el bundle desplegado.

**⏳ Pendientes (prioridad para siguientes fases):**
1. ~~`SECRET_KEY` con default inseguro~~ → resuelto (nov. 2026): el backend no arranca sin una clave segura.
2. ~~Sin rate limiting~~ → resuelto (nov. 2026) con `slowapi` (`services/limites.py`): login/registro/Google por IP, bloqueo de cuenta tras 5 contraseñas erróneas en 15 min, e IA por usuario. Almacenamiento en memoria: si algún día hay varias instancias/workers, usar Redis (`storage_uri`).
3. **JWT en `localStorage`**: expuesto a XSS. Aceptable para MVP; tenerlo presente.
4. ~~Pool de conexiones sin configurar~~ → resuelto (nov. 2026): `pool_pre_ping`, `pool_recycle` y tamaño configurable. Sigue siendo recomendable usar el host `-pooler` de Neon en `DATABASE_URL`.
5. **`inyectar_preguntas.py`** usa `pandas`/`openpyxl`, que no están en `requirements.txt` (script local).
6. **Dependencias fijadas** (`requirements.txt` con `==`, dic. 2026). `python-jose` y `passlib` apenas se mantienen: valorar migrar a `PyJWT` y `bcrypt` directo.

---

## 8. Roadmap sugerido (orden recomendado)

**Fase 1 — Solidez y seguridad (antes de abrir a alumnos):**
- `SECRET_KEY` obligatoria; validar formato de email (`EmailStr`) y política de contraseña.
- Unificar `respuesta_correcta` a letra A–D y corregir el bug del punto 7.2.
- Rate limiting en login e IA.
- Sacar el seed del arranque; limpiar ranking de datos falsos.
- Introducir Alembic para migraciones.

**Fase 2 — Escala a 200 concurrentes:**
- Neon pooled connection + pool SQLAlchemy (`pool_pre_ping=True`).
- Render: plan que no hiberne + `gunicorn -k uvicorn.workers.UvicornWorker -w N`.
- Cachear consultas frecuentes (ranking).

**Fase 3 — Responsive y UX:**
- Auditoría móvil de TestListado.
- Validar sesión al cargar la app llamando a `/api/auth/me` (evitar `nombre_usuario` obsoleto de localStorage).
- Recuperación de contraseña; estados de carga/error consistentes.

**Fase 4 — Gestión (panel de administración): ✅ hecha**
- Roles, panel `/admin`, CRUD e importación de contenido, métricas, Sentry y uso de Gemini. Pendiente opcional: rediseñar el ranking (hoy inserta una fila por intento con el nombre; considerar agregación por usuario).

**Al desplegar esta fase** (BD de Neon ya existente): ejecutar `alembic upgrade head` para aplicar la migración `0002` (columna `rol` + tabla `ia_llamadas`), y definir `ADMIN_EMAILS` con tu correo para tener el primer administrador.

**Actualización dic. 2026 (auditoría 4)**: aplicar la `0011` (un único fallo pendiente por alumno y pregunta; marca como repasados los duplicados pendientes) pegando `sql_neon/0011_fallo_pendiente_unico.sql` en el SQL Editor de Neon. Otros cambios: `MaterialTema.contenido`/`texto` son `deferred` (usar `undefer(...)` si hacen falta en una consulta); las subidas (`subir_material`, `importar_preguntas`, `sincronizar`) son `def` con lectura acotada (`services/subidas.py`); fallos de repaso siempre con `services/repaso.insertar_fallo_pendiente`; `apiFetch` solo reintenta GET/HEAD/PUT salvo `reintentar: true`; `vercel.json` lleva cabeceras de seguridad y una CSP en modo *Report-Only* (pasarla a obligatoria tras revisar la consola en producción).

**Actualización nov. 2026 (3)**: aplicar la `0010` (penalización, erratas, contraseñas temporales) pegando el contenido de `sql_neon/0010_penalizacion_erratas_contrasenas.sql` en el SQL Editor de Neon.

**Actualización nov. 2026 (2)**: aplicar la `0009` (RGPD, índices, texto de PDFs) pegando el contenido de `sql_neon/0009_rgpd_indices_texto_pdf.sql` en el SQL Editor de Neon.

**Actualización nov. 2026**: aplicar la `0008` (índice). Sin Python local, pegar `sql_neon/0008_indice_registro_fallos.sql` en el SQL Editor de Neon.

**Actualización oct. 2026**: aplicar la `0007` (sincronización con el Access). Sin Python local, pegar `sql_neon/0007_sincronizacion_access.sql` en el SQL Editor de Neon.

**Actualización sept. 2026**: al desplegar, ejecutar `alembic upgrade head` para aplicar la `0006` (tests multi-tema y modo en intentos). Es aditiva y copia el tema actual de cada test a la tabla nueva.

---

## 9. Despliegue

- **Frontend → Vercel**: build `npm run build`, variables `VITE_*` en el panel. Cada push a `main` despliega.
- **Backend → Render**: start command tipo `gunicorn main:app -k uvicorn.workers.UvicornWorker` (o `uvicorn main:app` en desarrollo), variables de entorno en el panel. Hoy no hay `Procfile`/`render.yaml` — considerar añadirlo.
- **DB → Neon**: usar la cadena **pooled** en `DATABASE_URL`.
- **CORS** (`main.py`): `ORIGENES_PERMITIDOS` = `FRONTEND_URL` (producción de Vercel) + localhost:5173 + `CORS_ORIGENES_EXTRA`. Al cambiar de dominio, añadirlo a esa variable en Render.

---

## 10. Reglas para Claude en este repo

- No introducir secretos en el código ni en commits. Usa variables de entorno y `.env.example`.
- No hacer `git push` ni desplegar sin que el usuario lo pida explícitamente.
- Al añadir endpoints protegidos, usar `Depends(get_current_user)` y derivar el `alumno_id` del token.
- Al añadir llamadas del frontend, usar `apiFetch`.
- Cambios en el modelo de datos → acompañarlos de migración (Alembic) cuando esté introducido; mientras tanto, documentar el `ALTER`.
- Preferir cambios pequeños y verificables; correr `npm run lint` en el frontend tras editar.
