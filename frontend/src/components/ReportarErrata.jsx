import React, { useState } from 'react';
import { apiFetch } from '../api';
import { TIPOS_ERRATA } from '../utils/erratas';

// Botón discreto para que el alumno avise de un error en una pregunta.
// Lo revisa el profesorado del curso en el panel (pestaña «Erratas»).
export default function ReportarErrata({ preguntaId }) {
  const [abierto, setAbierto] = useState(false);
  const [tipo, setTipo] = useState('respuesta_incorrecta');
  const [comentario, setComentario] = useState('');
  const [estado, setEstado] = useState('');   // '' | 'enviando' | 'enviado' | mensaje de error

  const enviar = async (e) => {
    e.preventDefault();
    setEstado('enviando');
    try {
      const r = await apiFetch(`/api/test/preguntas/${preguntaId}/reportar`, {
        method: 'POST', body: JSON.stringify({ tipo, comentario: comentario.trim() || null }), reintentar: false,
      });
      const datos = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(datos.detail || 'No se pudo enviar el aviso.');
      setEstado('enviado');
      setAbierto(false);
    } catch (err) {
      setEstado(err.message);
    }
  };

  if (estado === 'enviado') {
    return <p className="mt-4 text-xs text-green-700">✓ Gracias, el profesorado revisará esta pregunta.</p>;
  }

  return (
    <div className="mt-4">
      {!abierto ? (
        <button type="button" onClick={() => setAbierto(true)}
          className="text-xs text-gray-400 hover:text-orange-600 cursor-pointer">
          ⚑ Reportar un error en esta pregunta
        </button>
      ) : (
        <form onSubmit={enviar} className="p-3 rounded-xl bg-gray-50 border border-gray-200 space-y-2">
          <label className="block text-xs font-medium text-gray-600">
            ¿Qué le pasa a la pregunta?
            <select value={tipo} onChange={(e) => setTipo(e.target.value)}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-white border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500">
              {Object.entries(TIPOS_ERRATA).map(([v, t]) => <option key={v} value={v}>{t}</option>)}
            </select>
          </label>
          <label className="block text-xs font-medium text-gray-600">
            Comentario (opcional)
            <textarea value={comentario} onChange={(e) => setComentario(e.target.value)} maxLength={1000} rows={2}
              placeholder="Ej.: según el art. 21 de la Ley 39/2015 la correcta es la C"
              className="mt-1 w-full px-3 py-2 rounded-lg bg-white border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500" />
          </label>
          {estado && estado !== 'enviando' && <p role="alert" className="text-xs text-red-600">{estado}</p>}
          <div className="flex gap-2 justify-end">
            <button type="button" onClick={() => { setAbierto(false); setEstado(''); }}
              className="px-3 py-1.5 text-sm text-gray-500 cursor-pointer">Cancelar</button>
            <button type="submit" disabled={estado === 'enviando'}
              className="px-4 py-1.5 text-sm bg-gray-900 text-white rounded-lg cursor-pointer disabled:opacity-60">
              {estado === 'enviando' ? 'Enviando…' : 'Enviar aviso'}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
