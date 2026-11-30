import React, { useState, useEffect, useCallback } from 'react';
import { apiJson } from '../api';
import { Cargando, MensajeError } from './Estado';
import { TIPOS_ERRATA } from '../utils/erratas';


const fecha = (f) => (f ? new Date(f).toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short' }) : '');

// Panel del profesorado: erratas que avisan los alumnos en las preguntas de sus cursos.
// Para corregir la pregunta se usa la pestaña Tests; aquí se marca como resuelta.
export default function ErratasSection() {
  const [estado, setEstado] = useState('pendientes');
  const [reportes, setReportes] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(false);
  const [aviso, setAviso] = useState('');
  const [notas, setNotas] = useState({});

  const cargar = useCallback(() => {
    apiJson(`/api/admin/reportes?estado=${estado}`)
      .then((d) => { setReportes(d); setError(false); setCargando(false); })
      .catch(() => { setError(true); setCargando(false); });
  }, [estado]);
  useEffect(() => { cargar(); }, [cargar]);

  const cambiarEstado = (e) => { setCargando(true); setEstado(e); };

  const resolver = async (r, resuelto) => {
    setAviso('');
    try {
      await apiJson(`/api/admin/reportes/${r.id}`, {
        method: 'PUT', body: JSON.stringify({ resuelto, nota: notas[r.id] || r.nota_resolucion || null }),
      });
      setAviso(resuelto ? 'Marcado como resuelto.' : 'Vuelve a estar pendiente.');
      cargar();
    } catch (err) { setAviso(err.message); }
  };

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500">
        Avisos de los alumnos sobre preguntas con errores. Corrige la pregunta en la pestaña <strong>Tests</strong> y
        márcalo aquí como resuelto.
      </p>
      <div className="flex flex-wrap gap-2">
        {[['pendientes', 'Pendientes'], ['resueltos', 'Resueltos'], ['todos', 'Todos']].map(([id, texto]) => (
          <button key={id} onClick={() => cambiarEstado(id)}
            className={`px-3 py-1.5 rounded-lg text-sm cursor-pointer ${estado === id ? 'bg-gray-900 text-white' : 'bg-white border border-gray-200 text-gray-600'}`}>
            {texto}
          </button>
        ))}
      </div>
      {aviso && <p role="status" className="text-sm text-gray-700 bg-gray-50 border border-gray-200 rounded-xl px-4 py-2">{aviso}</p>}

      {cargando ? <Cargando texto="Cargando reportes..." className="py-12" />
        : error ? <MensajeError texto="No se pudieron cargar los reportes." onReintentar={() => { setCargando(true); cargar(); }} />
          : reportes.length === 0 ? (
            <p className="bg-white border border-gray-100 rounded-2xl p-6 text-sm text-gray-400 text-center">
              {estado === 'pendientes' ? '🎉 No hay erratas pendientes.' : 'No hay reportes.'}
            </p>
          ) : (
            <div className="space-y-3">
              {reportes.map((r) => {
                const p = r.pregunta;
                return (
                  <article key={r.id} className="bg-white border border-gray-100 rounded-2xl p-4 sm:p-5 shadow-sm">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className={`px-2 py-0.5 rounded-full font-semibold ${r.resuelto ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-800'}`}>
                        {r.resuelto ? 'Resuelto' : 'Pendiente'}
                      </span>
                      <span className="font-medium text-gray-700">{TIPOS_ERRATA[r.tipo] || r.tipo}</span>
                      <span className="text-gray-400">· {r.tema || 'Sin tema'}{r.test ? ` · Test ${r.test}` : ''} · {fecha(r.fecha)}{r.alumno ? ` · ${r.alumno}` : ''}</span>
                    </div>
                    {r.comentario && <p className="mt-2 text-sm text-gray-700 bg-orange-50 rounded-xl px-3 py-2">«{r.comentario}»</p>}
                    <div className="mt-3 text-sm text-gray-600">
                      <p className="font-medium text-gray-800">{p.enunciado}</p>
                      <ul className="mt-1 space-y-0.5">
                        {['a', 'b', 'c', 'd'].map((l) => (
                          <li key={l} className={p.respuestas_correctas.includes(l.toUpperCase()) ? 'text-green-700 font-medium' : ''}>
                            {l.toUpperCase()}) {p[`opcion_${l}`]}{p.respuestas_correctas.includes(l.toUpperCase()) ? '  ✓' : ''}
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div className="mt-3 flex flex-col sm:flex-row gap-2">
                      <input value={notas[r.id] ?? r.nota_resolucion ?? ''} maxLength={1000}
                        onChange={(e) => setNotas({ ...notas, [r.id]: e.target.value })}
                        placeholder="Nota interna (opcional): qué se ha corregido"
                        className="flex-1 px-3 py-2 rounded-xl bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500" />
                      <button onClick={() => resolver(r, !r.resuelto)}
                        className={`px-4 py-2 rounded-xl text-sm font-medium cursor-pointer ${r.resuelto ? 'border border-gray-200 text-gray-600' : 'bg-green-600 hover:bg-green-700 text-white'}`}>
                        {r.resuelto ? 'Reabrir' : '✓ Marcar como resuelto'}
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
    </div>
  );
}
