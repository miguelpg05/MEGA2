// URL base de la API. En producción/local puedes sobreescribirla definiendo
// VITE_API_URL en un archivo .env (ver frontend/.env.example).
// Valor por defecto: el backend de producción de Academia MEGA en Render.
export const API_BASE_URL = import.meta.env.VITE_API_URL || 'https://mega2-mi1o.onrender.com';

// Client ID de Google OAuth para "Iniciar sesión con Google" (ver frontend/.env.example).
export const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

// Política de privacidad. Por defecto, la página interna /privacidad (borrador a
// validar por la academia). Si la academia la publica en su web, basta con definir
// VITE_URL_PRIVACIDAD con esa dirección en Vercel.
export const URL_PRIVACIDAD = import.meta.env.VITE_URL_PRIVACIDAD || '/privacidad';
export const PRIVACIDAD_EXTERNA = /^https?:\/\//.test(URL_PRIVACIDAD);

// --- Datos de la academia (para reutilizar la plataforma con otra academia) ---
// Nombre que se muestra en la interfaz y en la pestaña del navegador.
export const NOMBRE_APP = import.meta.env.VITE_APP_NAME || 'Academia MEGA';
// Dominio de correo de las cuentas permitidas (debe coincidir con GOOGLE_HOSTED_DOMAIN del backend).
export const DOMINIO_PERMITIDO = import.meta.env.VITE_ALLOWED_DOMAIN || 'academiamega.net';

// Monitorización de errores del navegador (opcional): DSN del proyecto de Sentry.
export const SENTRY_DSN = import.meta.env.VITE_SENTRY_DSN || '';
export const ENTORNO = import.meta.env.VITE_ENTORNO || import.meta.env.MODE;
