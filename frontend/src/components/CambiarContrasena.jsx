import React, { useState } from 'react';
import { apiFetch } from '../api';
import { useAuth } from '../auth/AuthContext';

const MIN = 10;
const cumple = (p) => p.length >= MIN && /[a-zA-Z]/.test(p) && /\d/.test(p);
const campo = 'w-full px-4 py-2.5 rounded-xl bg-gray-50 border border-gray-200 focus:bg-white focus:ring-2 focus:ring-orange-500 outline-none text-sm';

// Formulario para cambiar la contraseña (lo usan la pantalla obligatoria tras una
// contraseña temporal y «Mi cuenta»).
export function FormularioContrasena({ onHecho, textoBoton = 'Cambiar contraseña' }) {
  const { recargar } = useAuth();
  const [actual, setActual] = useState('');
  const [nueva, setNueva] = useState('');
  const [repetida, setRepetida] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');

  const enviar = async (e) => {
    e.preventDefault();
    setError('');
    if (!cumple(nueva)) { setError(`La nueva contraseña debe tener al menos ${MIN} caracteres, con letras y números.`); return; }
    if (nueva !== repetida) { setError('Las dos contraseñas nuevas no coinciden.'); return; }
    setEnviando(true);
    try {
      const r = await apiFetch('/api/auth/cambiar-contrasena', {
        method: 'POST', body: JSON.stringify({ actual, nueva }), reintentar: false,
      });
      const datos = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(datos.detail || 'No se pudo cambiar la contraseña.');
      setActual(''); setNueva(''); setRepetida('');
      await recargar();
      onHecho?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <form onSubmit={enviar} className="space-y-3">
      <label className="block text-sm text-gray-600">
        Contraseña actual (o la temporal)
        <input type="password" autoComplete="current-password" required value={actual}
          onChange={(e) => setActual(e.target.value)} className={`${campo} mt-1`} />
      </label>
      <label className="block text-sm text-gray-600">
        Nueva contraseña
        <input type="password" autoComplete="new-password" required value={nueva}
          onChange={(e) => setNueva(e.target.value)} className={`${campo} mt-1`} />
      </label>
      <label className="block text-sm text-gray-600">
        Repite la nueva contraseña
        <input type="password" autoComplete="new-password" required value={repetida}
          onChange={(e) => setRepetida(e.target.value)} className={`${campo} mt-1`} />
      </label>
      <p className={`text-xs ${nueva && !cumple(nueva) ? 'text-amber-600' : 'text-gray-400'}`}>
        Mínimo {MIN} caracteres, con letras y números.
      </p>
      {error && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-xl px-3 py-2">{error}</p>}
      <button type="submit" disabled={enviando}
        className="w-full py-2.5 bg-orange-600 hover:bg-orange-700 text-white font-semibold rounded-xl cursor-pointer disabled:opacity-60">
        {enviando ? 'Guardando…' : textoBoton}
      </button>
    </form>
  );
}

// Pantalla obligatoria al entrar con una contraseña temporal dada por la dirección.
export default function CambiarContrasenaObligatorio() {
  const salir = async () => {
    try { await apiFetch('/api/auth/logout', { method: 'POST' }); } catch { /* da igual */ }
    localStorage.removeItem('token');
    window.location.href = '/login';
  };
  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center p-4 font-sans">
      <div role="dialog" aria-modal="true" aria-labelledby="titulo-contrasena"
        className="bg-white rounded-3xl p-6 sm:p-8 max-w-md w-full shadow-sm border border-gray-100">
        <img src="/logo-192.png" alt="" width="48" height="48" className="w-12 h-12 mb-4" />
        <h1 id="titulo-contrasena" className="text-xl font-bold text-gray-800">Crea tu contraseña</h1>
        <p className="text-gray-600 mt-2 mb-5 text-sm leading-relaxed">
          Has entrado con una contraseña temporal. Por seguridad, elige ahora una contraseña propia
          que solo conozcas tú.
        </p>
        <FormularioContrasena textoBoton="Guardar y entrar" />
        <button onClick={salir} className="w-full mt-3 py-2 text-sm text-gray-500 hover:text-gray-700 cursor-pointer">
          Salir
        </button>
      </div>
    </div>
  );
}
