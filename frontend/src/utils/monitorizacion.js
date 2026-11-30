// Monitorización de errores del navegador con Sentry, igual que el backend.
// Solo se activa si se define VITE_SENTRY_DSN (en Vercel). El SDK se carga aparte
// (import dinámico) para no engordar la carga inicial cuando no se usa.
// Privacidad: no se envían datos personales (sendDefaultPii: false), solo el
// identificador numérico del usuario si hay sesión.
import { SENTRY_DSN, ENTORNO } from '../config';

let sentry = null;
const pendientes = [];

export function iniciarMonitorizacion() {
  if (!SENTRY_DSN) return;
  import('@sentry/react')
    .then((S) => {
      S.init({
        dsn: SENTRY_DSN,
        environment: ENTORNO,
        sendDefaultPii: false,
        tracesSampleRate: 0,
        // Errores que no aportan nada (extensiones del navegador, cortes de red)
        ignoreErrors: ['ResizeObserver loop', 'Failed to fetch', 'NetworkError', 'Load failed'],
      });
      sentry = S;
      pendientes.splice(0).forEach(([error, extra]) => S.captureException(error, extra));
    })
    .catch(() => { /* sin monitorización: la app funciona igual */ });
}

export function informarError(error, componentStack) {
  const extra = componentStack ? { contexts: { react: { componentStack } } } : undefined;
  if (sentry) sentry.captureException(error, extra);
  else if (SENTRY_DSN) pendientes.push([error, extra]);
}

export function identificarUsuario(usuarioId) {
  if (sentry) sentry.setUser(usuarioId ? { id: String(usuarioId) } : null);
}
