import { API_BASE_URL } from './config';

function limpiarSesionLocal() {
  localStorage.removeItem('token');
  localStorage.removeItem('usuario_id');
  localStorage.removeItem('nombre_usuario');
}

// Error de sesión (401): no se debe reintentar, hay que ir al login.
class ErrorSesion extends Error {}

// Motivo del 401 (cabecera X-Motivo-Sesion del backend) -> aviso en el login
const MOTIVOS_SESION = {
  caducada: 'sesion_caducada',
  otro_dispositivo: 'sesion_otro_dispositivo',
  cerrada: 'sesion_cerrada',
};

// Esperas entre reintentos ante fallos de red. El backend en Render (plan free)
// se duerme tras un rato y tarda ~50s en despertar; durante ese arranque las
// peticiones fallan con "Failed to fetch". Con estos reintentos la llamada se
// recupera sola en lugar de mostrar un error al usuario.
const ESPERAS_MS = [2000, 4000, 8000, 12000, 20000];

const esperar = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Métodos que se pueden repetir sin efectos duplicados: solo estos se reintentan
// solos ante un fallo de red (un POST repetido podría crear dos preguntas, gastar
// dos veces el cupo de la IA, etc.). DELETE no: repetido daría un 404 engañoso.
const METODOS_REINTENTABLES = ['GET', 'HEAD', 'PUT'];

// Tiempo máximo de espera de las lecturas (GET/HEAD). Las escrituras no tienen
// tope por defecto (abortar una que sí llegó al servidor invitaría a repetirla);
// se puede fijar uno con la opción `timeoutMs`.
const TIMEOUT_LECTURA_MS = 60000;

// Wrapper de fetch: añade la cabecera Authorization automáticamente, reintenta
// ante fallos de red y, si el backend responde 401 (token inválido o sesión
// abierta en otro dispositivo), cierra la sesión local y redirige al login.
// Opción `reintentar`: por defecto solo se reintentan GET, HEAD y PUT. Pasa
// `reintentar: true` en un POST que se pueda repetir sin duplicar nada (login,
// generar un test…) y `reintentar: false` en envíos que guardan datos.
// Opción `timeoutMs`: aborta la petición si tarda más (cuenta como fallo de red).
// Opción `gestionar401: false`: un 401 NO cierra la sesión ni redirige; se devuelve
// la respuesta tal cual. Úsala en el propio login, donde un 401 significa
// «credenciales o token de Google no válidos» y hay que mostrar `detail`.
export async function apiFetch(path, opciones = {}) {
  const metodo = (opciones.method || 'GET').toUpperCase();
  const esLectura = metodo === 'GET' || metodo === 'HEAD';
  const {
    reintentar = METODOS_REINTENTABLES.includes(metodo),
    gestionar401 = true,
    timeoutMs = esLectura ? TIMEOUT_LECTURA_MS : null,
    ...options
  } = opciones;
  const esperas = reintentar ? ESPERAS_MS : [];
  const token = localStorage.getItem('token');
  // No forzamos Content-Type JSON cuando el body es FormData (subida de ficheros):
  // el navegador debe poner el boundary multipart automáticamente.
  const esFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
  const headers = {
    ...(options.body && !esFormData ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...options.headers,
  };

  for (let intento = 0; intento <= esperas.length; intento++) {
    const controlador = timeoutMs ? new AbortController() : null;
    const temporizador = controlador ? setTimeout(() => controlador.abort(), timeoutMs) : null;
    try {
      const response = await fetch(`${API_BASE_URL}${path}`, {
        ...options,
        headers,
        ...(controlador ? { signal: controlador.signal } : {}),
      });

      if (response.status === 401 && gestionar401) {
        limpiarSesionLocal();
        const motivo = MOTIVOS_SESION[response.headers.get('X-Motivo-Sesion')] || 'sesion_cerrada';
        if (!window.location.pathname.startsWith('/login')) {
          // Sin token no había sesión que avisar: solo se va al login
          window.location.href = token ? `/login?motivo=${motivo}` : '/login';
        }
        throw new ErrorSesion('La sesión ya no es válida. Inicia sesión de nuevo.');
      }

      return response;
    } catch (err) {
      // Un 401 gestionado no se reintenta.
      if (err instanceof ErrorSesion) throw err;
      // Fallo de red (o tiempo agotado): reintentamos si aún quedan intentos.
      if (intento < esperas.length) {
        await esperar(esperas[intento]);
      }
    } finally {
      if (temporizador) clearTimeout(temporizador);
    }
  }

  throw new Error(
    'No se pudo conectar con el servidor. Puede estar arrancando: espera unos segundos y vuelve a intentarlo.'
  );
}

// Helper que devuelve el JSON ya parseado y lanza Error(detail) si la respuesta no es OK.
export async function apiJson(path, options = {}) {
  const response = await apiFetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || 'Ha ocurrido un error en la petición.');
  }
  return data;
}
