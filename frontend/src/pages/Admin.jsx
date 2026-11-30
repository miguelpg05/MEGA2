import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { apiFetch, apiJson } from '../api';
import { Cargando, MensajeError } from '../components/Estado';
import { useAuth } from '../auth/AuthContext';
import SincronizacionAccess from '../components/SincronizacionAccess';
import ErratasSection from '../components/ErratasPanel';
import { useTituloPagina } from '../utils/titulo';
import { DOMINIO_PERMITIDO } from '../config';

// Etiquetas legibles de los roles
const ETIQUETA_ROL = {
  estudiante: 'Estudiante',
  admin: 'Administrador (profesor)',
  superadmin: 'Superadministrador',
};

// Tarjeta de métrica (a nivel de módulo para no recrearla en cada render)
function MetricaCard({ titulo, valor, sub }) {
  return (
    <div className="bg-white border border-gray-100 rounded-2xl p-5 shadow-sm">
      <p className="text-sm text-gray-500">{titulo}</p>
      <p className="text-3xl font-bold text-gray-800 mt-1">{valor}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
    </div>
  );
}

// ==========================================
// Sección: MÉTRICAS
// ==========================================
function MetricasSection() {
  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(false);

  const cargar = useCallback(() => {
    apiJson('/api/admin/metricas')
      .then((d) => { setDatos(d); setError(false); setCargando(false); })
      .catch(() => { setError(true); setCargando(false); });
  }, []);
  useEffect(() => { cargar(); }, [cargar]);
  const reintentar = () => { setCargando(true); setError(false); cargar(); };

  if (cargando) return <Cargando texto="Cargando métricas..." className="py-12" />;
  if (error || !datos) return <MensajeError texto="No se pudieron cargar las métricas." onReintentar={reintentar} />;

  return (
    <div className="space-y-8">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricaCard titulo="Usuarios" valor={datos.usuarios_total} />
        <MetricaCard titulo="Estudiantes" valor={datos.alumnos_total} />
        <MetricaCard titulo="Activos (7d)" valor={datos.alumnos_activos_7d} />
        {datos.ia && (
          <MetricaCard
            titulo="Llamadas IA"
            valor={datos.ia.total}
            sub={`Hoy: ${datos.ia.hoy} · 7d: ${datos.ia.ultimos_7d} · ${datos.ia.tokens_totales} tokens`}
          />
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white border border-gray-100 rounded-2xl p-5 shadow-sm">
          <h3 className="font-semibold text-gray-800 mb-3">Progreso medio por tema</h3>
          {datos.progreso_por_tema.length === 0 ? (
            <p className="text-sm text-gray-400">Aún no hay respuestas registradas.</p>
          ) : (
            <div className="space-y-3">
              {datos.progreso_por_tema.map((t) => (
                <div key={t.tema_id}>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="text-gray-700 truncate pr-2">{t.nombre}</span>
                    <span className="font-semibold text-gray-800">{t.porcentaje}%</span>
                  </div>
                  <div className="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
                    <div className="h-full bg-orange-500 rounded-full" style={{ width: `${t.porcentaje}%` }} />
                  </div>
                  <p className="text-xs text-gray-400 mt-1">{t.respuestas} respuestas</p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white border border-gray-100 rounded-2xl p-5 shadow-sm">
          <h3 className="font-semibold text-gray-800 mb-3">Preguntas más falladas</h3>
          {datos.preguntas_mas_falladas.length === 0 ? (
            <p className="text-sm text-gray-400">Todavía no hay fallos registrados.</p>
          ) : (
            <ol className="space-y-2 list-decimal list-inside">
              {datos.preguntas_mas_falladas.map((p) => (
                <li key={p.pregunta_id} className="text-sm text-gray-700">
                  <span className="text-gray-500">({p.veces_fallada})</span> {p.enunciado}
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>
    </div>
  );
}

// ==========================================
// Sección: CURSOS (solo superadmin)
// ==========================================
function CursosSection() {
  const [cursos, setCursos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(false);
  const [nombre, setNombre] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [aviso, setAviso] = useState('');

  const cargar = useCallback(() => {
    apiJson('/api/admin/cursos')
      .then((d) => { setCursos(d); setError(false); setCargando(false); })
      .catch(() => { setError(true); setCargando(false); });
  }, []);
  useEffect(() => { cargar(); }, [cargar]);
  const reintentar = () => { setCargando(true); setError(false); cargar(); };

  const crear = async (e) => {
    e.preventDefault();
    setAviso('');
    try {
      await apiJson('/api/admin/cursos', { method: 'POST', body: JSON.stringify({ nombre, descripcion }) });
      setNombre(''); setDescripcion('');
      cargar();
    } catch (err) { setAviso(err.message); }
  };

  const cambiarPenalizacion = async (c, valor) => {
    setAviso('');
    try {
      await apiJson(`/api/admin/cursos/${c.id}`, {
        method: 'PUT',
        body: JSON.stringify({ nombre: c.nombre, descripcion: c.descripcion, penalizacion_examen: Number(valor) }),
      });
      cargar();
    } catch (err) { setAviso(err.message); }
  };

  const borrar = async (id) => {
    if (!window.confirm('¿Eliminar este curso?')) return;
    try { await apiJson(`/api/admin/cursos/${id}`, { method: 'DELETE' }); cargar(); }
    catch (err) { setAviso(err.message); }
  };

  if (cargando) return <Cargando texto="Cargando cursos..." className="py-12" />;
  if (error) return <MensajeError texto="No se pudieron cargar los cursos." onReintentar={reintentar} />;

  return (
    <div className="space-y-6">
      <form onSubmit={crear} className="bg-white border border-gray-100 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row gap-3">
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} required placeholder="Nombre del curso (ej. Auxiliar Administrativo)"
          className="flex-1 px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
        <input value={descripcion} onChange={(e) => setDescripcion(e.target.value)} placeholder="Descripción (opcional)"
          className="flex-1 px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
        <button className="px-5 py-2 bg-orange-500 hover:bg-orange-600 text-white font-medium rounded-xl cursor-pointer">Crear curso</button>
      </form>
      {aviso && <p className="text-sm text-red-600">{aviso}</p>}

      <div className="bg-white border border-gray-100 rounded-2xl shadow-sm divide-y divide-gray-100">
        {cursos.length === 0 ? <p className="p-5 text-sm text-gray-400">No hay cursos todavía. Crea el primero arriba.</p> :
          cursos.map((c) => (
            <div key={c.id} className="p-4 flex flex-col sm:flex-row sm:justify-between sm:items-center gap-3">
              <div className="min-w-0">
                <p className="font-medium text-gray-800 truncate">{c.nombre}</p>
                <p className="text-xs text-gray-400 truncate">ID {c.id}{c.descripcion ? ` · ${c.descripcion}` : ''}</p>
              </div>
              <div className="shrink-0 flex flex-wrap items-center gap-2">
                <label className="text-xs text-gray-500 flex items-center gap-2">
                  Penalización por fallo (examen)
                  <select value={String(c.penalizacion_examen ?? 0)} onChange={(e) => cambiarPenalizacion(c, e.target.value)}
                    className="px-2 py-1.5 rounded-lg bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500">
                    {[...new Set([0, 0.25, 0.33, 0.5, 1, Number(c.penalizacion_examen ?? 0)])].sort((a, b) => a - b).map((v) => (
                      <option key={v} value={String(v)}>{v === 0 ? 'Sin penalización' : `−${String(v).replace('.', ',')}`}</option>
                    ))}
                  </select>
                </label>
                <button onClick={() => borrar(c.id)} className="text-sm text-red-600 hover:bg-red-50 px-3 py-1.5 rounded-lg cursor-pointer">Eliminar</button>
              </div>
            </div>
          ))}
      </div>
    </div>
  );
}

// ==========================================
// Material (PDFs) de un tema
// ==========================================
function MaterialesTema({ temaId }) {
  const [materiales, setMateriales] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [errorCarga, setErrorCarga] = useState('');
  const [aviso, setAviso] = useState('');
  const fileRef = useRef(null);

  const cargar = useCallback(() => {
    apiJson(`/api/admin/temas/${temaId}/materiales`)
      .then((d) => { setMateriales(d); setErrorCarga(''); setCargando(false); })
      .catch((err) => {
        // No ocultamos el fallo tras un "sin PDFs": mostramos el error real.
        setErrorCarga(err.message || 'No se pudo cargar el material.');
        setMateriales([]);
        setCargando(false);
      });
  }, [temaId]);
  useEffect(() => { cargar(); }, [cargar]);

  const subir = async (e) => {
    const archivo = e.target.files?.[0];
    if (!archivo) return;
    setAviso('Subiendo…');
    try {
      const fd = new FormData();
      fd.append('archivo', archivo);
      await apiJson(`/api/admin/temas/${temaId}/materiales`, { method: 'POST', body: fd });
      setAviso('');
      cargar();
    } catch (err) { setAviso(err.message); }
    finally { if (fileRef.current) fileRef.current.value = ''; }
  };

  const borrar = async (id) => {
    if (!window.confirm('¿Eliminar este PDF?')) return;
    setAviso('');
    try { await apiJson(`/api/admin/materiales/${id}`, { method: 'DELETE' }); cargar(); }
    catch (err) { setAviso(err.message); }
  };

  const enMB = (b) => `${((b || 0) / (1024 * 1024)).toFixed(2)} MB`;

  return (
    <div className="mt-3 bg-gray-50 rounded-xl p-4 space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h4 className="text-sm font-semibold text-gray-700">Material (PDF)</h4>
        <label className="text-sm text-gray-600 cursor-pointer bg-white border border-gray-200 hover:bg-gray-100 px-3 py-1.5 rounded-lg">
          + Añadir PDF
          <input ref={fileRef} type="file" accept="application/pdf,.pdf" onChange={subir} className="hidden" />
        </label>
      </div>
      {aviso && <p className="text-sm text-red-600">{aviso}</p>}
      {cargando ? (
        <p className="text-sm text-gray-400">Cargando…</p>
      ) : errorCarga ? (
        <div className="text-sm text-red-600 bg-red-50 rounded-lg p-3">
          <p className="font-medium">{errorCarga}</p>
          <button onClick={cargar} className="mt-2 text-xs underline cursor-pointer">Reintentar</button>
        </div>
      ) : materiales.length === 0 ? (
        <p className="text-sm text-gray-400">Este tema no tiene PDFs todavía.</p>
      ) : (
        <ul className="space-y-2">
          {materiales.map((m) => (
            <li key={m.id} className="flex justify-between items-center gap-3 bg-white rounded-lg px-3 py-2 border border-gray-100">
              <span className="text-sm text-gray-700 truncate">
                📄 {m.nombre_archivo} <span className="text-gray-400">({enMB(m.tamano_bytes)})</span>
              </span>
              <button onClick={() => borrar(m.id)} className="shrink-0 text-xs text-red-600 hover:bg-red-50 px-2 py-1 rounded cursor-pointer">Eliminar</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// Una fila de tema: ver, editar el nombre/bloque/curso y gestionar su material
function TemaFila({ tema, cursos, onRecargar, onAviso }) {
  const [editando, setEditando] = useState(false);
  const [abierto, setAbierto] = useState(false);
  const [nombre, setNombre] = useState(tema.nombre);
  const [bloque, setBloque] = useState(tema.bloque || '');
  const [cursoId, setCursoId] = useState(tema.curso_id || '');

  const guardar = async () => {
    onAviso('');
    try {
      await apiJson(`/api/admin/temas/${tema.id}`, {
        method: 'PUT',
        body: JSON.stringify({ nombre, bloque, curso_id: cursoId ? Number(cursoId) : null }),
      });
      setEditando(false);
      onRecargar();
    } catch (err) { onAviso(err.message); }
  };

  const borrar = async () => {
    if (!window.confirm('¿Eliminar este tema? También se borrará su material.')) return;
    onAviso('');
    try { await apiJson(`/api/admin/temas/${tema.id}`, { method: 'DELETE' }); onRecargar(); }
    catch (err) { onAviso(err.message); }
  };

  const nombreCurso = cursos.find((c) => c.id === tema.curso_id)?.nombre || 'Sin curso';

  return (
    <div className="p-4">
      {editando ? (
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
          <input value={nombre} onChange={(e) => setNombre(e.target.value)} placeholder="Nombre del tema"
            className="px-3 py-2 rounded-lg bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
          <input value={bloque} onChange={(e) => setBloque(e.target.value)} placeholder="Bloque"
            className="px-3 py-2 rounded-lg bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
          <select value={cursoId} onChange={(e) => setCursoId(e.target.value)}
            className="px-3 py-2 rounded-lg bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500">
            <option value="">Sin curso</option>
            {cursos.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select>
          <div className="flex gap-2">
            <button onClick={guardar} className="flex-1 px-3 py-2 bg-orange-500 hover:bg-orange-600 text-white text-sm font-medium rounded-lg cursor-pointer">Guardar</button>
            <button onClick={() => setEditando(false)} className="px-3 py-2 bg-gray-100 text-gray-600 text-sm rounded-lg cursor-pointer">Cancelar</button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap justify-between items-center gap-3">
          <div className="min-w-0">
            <p className="font-medium text-gray-800 truncate">{tema.nombre}</p>
            <p className="text-xs text-gray-400 truncate">ID {tema.id} · {nombreCurso}{tema.bloque ? ` · ${tema.bloque}` : ''}</p>
          </div>
          <div className="flex gap-2 shrink-0">
            <button onClick={() => setAbierto(!abierto)} className="text-sm text-gray-600 hover:bg-gray-100 px-3 py-1.5 rounded-lg cursor-pointer">
              {abierto ? 'Ocultar' : '📄 Material'}
            </button>
            <button onClick={() => setEditando(true)} className="text-sm text-orange-600 hover:bg-orange-50 px-3 py-1.5 rounded-lg cursor-pointer">Editar</button>
            <button onClick={borrar} className="text-sm text-red-600 hover:bg-red-50 px-3 py-1.5 rounded-lg cursor-pointer">Eliminar</button>
          </div>
        </div>
      )}
      {abierto && !editando && <MaterialesTema temaId={tema.id} />}
    </div>
  );
}

// ==========================================
// Sección: TEMAS (con curso)
// ==========================================
function TemasSection() {
  const [temas, setTemas] = useState([]);
  const [cursos, setCursos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(false);
  const [nombre, setNombre] = useState('');
  const [bloque, setBloque] = useState('');
  const [cursoId, setCursoId] = useState('');
  const [aviso, setAviso] = useState('');

  const cargar = useCallback(() => {
    Promise.all([apiJson('/api/admin/temas'), apiJson('/api/admin/cursos')])
      .then(([t, c]) => { setTemas(t); setCursos(c); setError(false); setCargando(false); })
      .catch(() => { setError(true); setCargando(false); });
  }, []);
  useEffect(() => { cargar(); }, [cargar]);
  const reintentar = () => { setCargando(true); setError(false); cargar(); };

  const crear = async (e) => {
    e.preventDefault();
    setAviso('');
    try {
      await apiJson('/api/admin/temas', {
        method: 'POST',
        body: JSON.stringify({ nombre, bloque, curso_id: cursoId ? Number(cursoId) : null }),
      });
      setNombre(''); setBloque(''); setCursoId('');
      cargar();
    } catch (err) { setAviso(err.message); }
  };

  if (cargando) return <Cargando texto="Cargando temas..." className="py-12" />;
  if (error) return <MensajeError texto="No se pudieron cargar los temas." onReintentar={reintentar} />;

  return (
    <div className="space-y-6">
      {cursos.length === 0 && (
        <p className="text-sm text-amber-700 bg-amber-50 p-3 rounded-xl">
          No tienes ningún curso asignado. Los temas deben pertenecer a un curso.
        </p>
      )}

      <form onSubmit={crear} className="bg-white border border-gray-100 rounded-2xl p-5 shadow-sm grid grid-cols-1 sm:grid-cols-4 gap-3">
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} required placeholder="Nombre del tema"
          className="px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
        <input value={bloque} onChange={(e) => setBloque(e.target.value)} placeholder="Bloque (opcional)"
          className="px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
        <select value={cursoId} onChange={(e) => setCursoId(e.target.value)} required
          className="px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500">
          <option value="">Curso…</option>
          {cursos.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
        </select>
        <button className="px-5 py-2 bg-orange-500 hover:bg-orange-600 text-white font-medium rounded-xl cursor-pointer">Crear tema</button>
      </form>
      {aviso && <p className="text-sm text-red-600">{aviso}</p>}

      <div className="bg-white border border-gray-100 rounded-2xl shadow-sm divide-y divide-gray-100">
        {temas.length === 0 ? <p className="p-5 text-sm text-gray-400">No hay temas.</p> :
          temas.map((t) => (
            <TemaFila key={t.id} tema={t} cursos={cursos} onRecargar={cargar} onAviso={setAviso} />
          ))}
      </div>
    </div>
  );
}

// ==========================================
// Sección: TESTS (nombre libre y uno o varios temas)
// ==========================================

// Selector de temas con casillas, agrupado por curso. El primero marcado es el
// tema principal (el que se propone por defecto a las preguntas nuevas).
function SelectorTemas({ temas, seleccion, onChange }) {
  const grupos = [];
  const porCurso = new Map();
  temas.forEach((t) => {
    const clave = t.curso_id ?? 'sin';
    if (!porCurso.has(clave)) {
      const g = { clave, nombre: t.curso || 'Sin curso', temas: [] };
      porCurso.set(clave, g);
      grupos.push(g);
    }
    porCurso.get(clave).temas.push(t);
  });
  const alternar = (id) => onChange(seleccion.includes(id) ? seleccion.filter((x) => x !== id) : [...seleccion, id]);

  if (temas.length === 0) return <p className="text-sm text-gray-400">Crea antes algún tema.</p>;
  return (
    <div className="space-y-3 max-h-64 overflow-y-auto pr-1">
      {grupos.map((g) => (
        <div key={g.clave}>
          {grupos.length > 1 && <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1.5">{g.nombre}</p>}
          <div className="flex flex-wrap gap-2">
            {g.temas.map((t) => {
              const marcado = seleccion.includes(t.id);
              const principal = seleccion[0] === t.id;
              return (
                <button type="button" key={t.id} onClick={() => alternar(t.id)}
                  className={`px-3 py-1.5 rounded-lg border text-sm cursor-pointer transition-colors ${marcado ? 'bg-orange-50 border-orange-400 text-orange-700 font-medium' : 'bg-gray-50 border-gray-200 text-gray-600 hover:border-orange-300'}`}>
                  {marcado ? '✓ ' : ''}{t.nombre}
                  {principal && seleccion.length > 1 && <span className="ml-1 text-[10px] uppercase opacity-70">(principal)</span>}
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}

function TestsSection() {
  const [temas, setTemas] = useState([]);
  const [tests, setTests] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(false);
  const [nombre, setNombre] = useState('');
  const [temaIds, setTemaIds] = useState([]);
  const [filtroTema, setFiltroTema] = useState('');
  const [aviso, setAviso] = useState('');
  const [abiertoId, setAbiertoId] = useState(null); // test cuya edición está desplegada
  const [importInfo, setImportInfo] = useState(null); // { texto, errores: [], tipo }
  const fileRef = useRef(null);

  const cargar = useCallback(() => {
    return Promise.all([apiJson('/api/admin/temas'), apiJson('/api/admin/tests')])
      .then(([ts, tp]) => { setTemas(ts); setTests(tp); setError(false); setCargando(false); })
      .catch(() => { setError(true); setCargando(false); });
  }, []);
  useEffect(() => { cargar(); }, [cargar]);
  const reintentar = () => { setCargando(true); setError(false); cargar(); };

  const crear = async (e) => {
    e.preventDefault();
    setAviso('');
    if (!nombre.trim()) { setAviso('Escribe un nombre para el test.'); return; }
    if (temaIds.length === 0) { setAviso('Asigna el test al menos a un tema.'); return; }
    try {
      const nuevo = await apiJson('/api/admin/tests', {
        method: 'POST',
        body: JSON.stringify({ numero_test: nombre, tema_ids: temaIds, total_preguntas: 10 }),
      });
      setNombre(''); setTemaIds([]); setFiltroTema('');
      await cargar();
      // Abrimos directamente su edición para empezar a añadir preguntas
      setAbiertoId(nuevo.id);
      setTimeout(() => document.getElementById(`test-${nuevo.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 100);
    } catch (err) { setAviso(err.message); }
  };

  const borrar = async (id) => {
    if (!window.confirm('¿Eliminar este test? Se borrarán también sus preguntas.')) return;
    try {
      await apiJson(`/api/admin/tests/${id}`, { method: 'DELETE' });
      if (abiertoId === id) setAbiertoId(null);
      cargar();
    } catch (err) { setAviso(err.message); }
  };

  // Guarda nombre y temas. Devuelve '' si fue bien o el mensaje de error.
  const editar = async (id, numero_test, tema_ids) => {
    try {
      await apiJson(`/api/admin/tests/${id}`, {
        method: 'PUT',
        body: JSON.stringify({ numero_test, tema_ids, total_preguntas: 10 }),
      });
      await cargar();
      return '';
    } catch (err) { return err.message; }
  };

  const importar = async (e) => {
    const archivo = e.target.files?.[0];
    if (!archivo) return;
    setImportInfo({ texto: 'Importando…', errores: [], tipo: 'info' });
    try {
      const fd = new FormData();
      fd.append('archivo', archivo);
      const res = await apiJson('/api/admin/preguntas/importar', { method: 'POST', body: fd });
      const partes = [`${res.creadas} pregunta${res.creadas === 1 ? '' : 's'} importada${res.creadas === 1 ? '' : 's'}`];
      if (res.omitidas) partes.push(`${res.omitidas} ya existían en su test y se han omitido`);
      if (res.errores.length) partes.push(`${res.errores.length} fila${res.errores.length === 1 ? '' : 's'} con errores (no importadas)`);
      setImportInfo({ texto: partes.join(' · ') + '.', errores: res.errores, tipo: res.errores.length ? 'aviso' : 'ok' });
      cargar();
    } catch (err) { setImportInfo({ texto: err.message, errores: [], tipo: 'error' }); }
    finally { if (fileRef.current) fileRef.current.value = ''; }
  };

  const descargarPlantilla = async () => {
    try {
      const r = await apiFetch('/api/admin/preguntas/plantilla');
      if (!r.ok) throw new Error('No se pudo descargar la plantilla.');
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = 'plantilla_preguntas.xlsx';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) { setImportInfo({ texto: err.message, errores: [], tipo: 'error' }); }
  };

  if (cargando) return <Cargando texto="Cargando tests..." className="py-12" />;
  if (error) return <MensajeError texto="No se pudieron cargar los tests." onReintentar={reintentar} />;

  const visibles = filtroTema ? tests.filter((t) => (t.tema_ids || []).includes(Number(filtroTema))) : tests;

  return (
    <div className="space-y-6">
      {/* Importación masiva */}
      <div className="bg-white border border-gray-100 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center gap-3">
        <div className="flex-1 text-sm text-gray-500">
          <p className="font-semibold text-gray-700">Importar preguntas desde Excel/CSV</p>
          <p className="text-xs mt-1">
            Descarga la plantilla: trae la lista de temas con su ID y las instrucciones. Los tests que no existan se crean solos,
            las filas con errores no se importan y las preguntas que ya estén en su test se omiten (puedes reimportar sin duplicar).
          </p>
        </div>
        <div className="flex flex-col sm:flex-row gap-2 shrink-0">
          <button type="button" onClick={descargarPlantilla}
            className="text-sm text-orange-600 hover:bg-orange-50 border border-orange-200 px-4 py-2 rounded-xl cursor-pointer">
            ⬇ Descargar plantilla
          </button>
          <label className="text-sm text-gray-600 cursor-pointer bg-gray-100 hover:bg-gray-200 px-4 py-2 rounded-xl text-center">
            Importar Excel / CSV
            <input ref={fileRef} type="file" accept=".csv,.xlsx,.txt" onChange={importar} className="hidden" />
          </label>
        </div>
      </div>
      {importInfo && (
        <div role="status" className={`text-sm rounded-xl px-4 py-3 border ${
          importInfo.tipo === 'error' ? 'bg-red-50 border-red-200 text-red-700'
            : importInfo.tipo === 'aviso' ? 'bg-amber-50 border-amber-200 text-amber-800'
            : importInfo.tipo === 'ok' ? 'bg-green-50 border-green-200 text-green-700'
            : 'bg-gray-50 border-gray-200 text-gray-600'}`}>
          <p className="font-medium">{importInfo.texto}</p>
          {importInfo.errores.length > 0 && (
            <ul className="mt-2 space-y-1 max-h-48 overflow-y-auto text-xs list-disc pl-5">
              {importInfo.errores.map((e) => <li key={e}>{e}</li>)}
            </ul>
          )}
        </div>
      )}

      <form onSubmit={crear} className="bg-white border border-gray-100 rounded-2xl p-5 shadow-sm space-y-4">
        <h4 className="font-semibold text-gray-700">Nuevo test</h4>
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={120}
          placeholder="Nombre del test (cualquier texto: «001», «Simulacro 3», «Repaso bloque I»…)"
          className="w-full px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
        <div>
          <p className="text-sm text-gray-500 mb-2">Temas a los que se asigna <span className="text-gray-400">(puedes marcar varios)</span></p>
          <SelectorTemas temas={temas} seleccion={temaIds} onChange={setTemaIds} />
        </div>
        <div className="flex justify-end">
          <button className="px-5 py-2 bg-orange-500 hover:bg-orange-600 text-white font-medium rounded-xl cursor-pointer">Crear test</button>
        </div>
      </form>
      {aviso && <p className="text-sm text-red-600">{aviso}</p>}

      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <p className="text-sm text-gray-500">{visibles.length} test{visibles.length === 1 ? '' : 's'}</p>
        <select value={filtroTema} onChange={(e) => setFiltroTema(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500">
          <option value="">Todos los temas</option>
          {temas.map((t) => <option key={t.id} value={t.id}>{t.nombre}</option>)}
        </select>
      </div>

      <div className="bg-white border border-gray-100 rounded-2xl shadow-sm divide-y divide-gray-100">
        {visibles.length === 0 ? <p className="p-5 text-sm text-gray-400">No hay tests.</p> :
          visibles.map((t) => (
            <TestFila key={t.id} test={t} temas={temas}
              abierto={abiertoId === t.id}
              onAbrir={() => setAbiertoId(t.id)}
              onCerrar={() => setAbiertoId(null)}
              onEditar={editar} onBorrar={borrar} onCambioPreguntas={cargar} />
          ))}
      </div>
    </div>
  );
}

// Una fila de test. Al pulsar "Editar" se despliega: nombre y temas arriba y,
// debajo, la gestión de sus preguntas (el antiguo apartado "Preguntas").
function TestFila({ test, temas, abierto, onAbrir, onCerrar, onEditar, onBorrar, onCambioPreguntas }) {
  const [nombre, setNombre] = useState(test.numero_test);
  const [temaIds, setTemaIds] = useState(test.tema_ids || (test.tema_id ? [test.tema_id] : []));
  const [estado, setEstado] = useState(''); // mensaje tras guardar los datos del test
  const temasDelTest = test.temas || [];
  // Temas del test que este usuario no gestiona (otros cursos): se conservan al guardar
  const ajenos = temasDelTest.filter((t) => !temas.some((x) => x.id === t.id));

  const empezar = () => {
    setNombre(test.numero_test);
    setTemaIds(test.tema_ids || []);
    setEstado('');
    onAbrir();
  };

  const guardar = async () => {
    setEstado('Guardando…');
    const errorMsg = await onEditar(test.id, nombre, temaIds);
    setEstado(errorMsg ? `❌ ${errorMsg}` : '✓ Cambios guardados');
  };

  const cabecera = (
    <div className="flex justify-between items-start gap-3">
      <div className="min-w-0">
        <p className="font-medium text-gray-800 break-words">{test.numero_test}</p>
        <div className="flex flex-wrap gap-1.5 mt-1.5">
          {temasDelTest.map((t) => (
            <span key={t.id} className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full">{t.nombre}</span>
          ))}
        </div>
        <p className="text-xs text-gray-400 mt-1">ID {test.id} · {test.num_preguntas ?? 0} preguntas</p>
      </div>
      <div className="flex gap-2 shrink-0">
        {abierto ? (
          <button onClick={onCerrar} className="text-sm text-gray-600 bg-gray-100 hover:bg-gray-200 px-3 py-1.5 rounded-lg cursor-pointer">Cerrar</button>
        ) : (
          <button onClick={empezar} className="text-sm text-orange-600 hover:bg-orange-50 px-3 py-1.5 rounded-lg cursor-pointer">Editar</button>
        )}
        <button onClick={() => onBorrar(test.id)} className="text-sm text-red-600 hover:bg-red-50 px-3 py-1.5 rounded-lg cursor-pointer">Eliminar</button>
      </div>
    </div>
  );

  if (!abierto) {
    return <div id={`test-${test.id}`} className="p-4 scroll-mt-4">{cabecera}</div>;
  }

  return (
    <div id={`test-${test.id}`} className="p-4 space-y-5 bg-orange-50/30 scroll-mt-4">
      {cabecera}

      {/* 1. Datos del test: nombre, temas y cursos */}
      <div className="bg-white border border-gray-100 rounded-2xl p-4 space-y-3">
        <h4 className="font-semibold text-gray-700 text-sm">Datos del test</h4>
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={120}
          className="w-full px-3 py-2 rounded-lg bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
        <SelectorTemas temas={temas} seleccion={temaIds} onChange={setTemaIds} />
        {ajenos.length > 0 && (
          <p className="text-xs text-gray-400">También asignado a temas de otros cursos (se mantienen): {ajenos.map((t) => t.nombre).join(', ')}</p>
        )}
        <div className="flex flex-wrap items-center justify-end gap-3">
          {estado && <span className={`text-sm ${estado.startsWith('❌') ? 'text-red-600' : 'text-gray-500'}`}>{estado}</span>}
          <button onClick={guardar} className="px-4 py-2 bg-orange-500 hover:bg-orange-600 text-white text-sm font-medium rounded-lg cursor-pointer">Guardar nombre y temas</button>
        </div>
      </div>

      {/* 2. Preguntas del test (antiguo apartado "Preguntas") */}
      <PreguntasDelTest test={test} onCambio={onCambioPreguntas} />
    </div>
  );
}

// ==========================================
// Preguntas de un test (dentro de la edición del test)
// ==========================================
const PREGUNTA_VACIA = { enunciado: '', opcion_a: '', opcion_b: '', opcion_c: '', opcion_d: '', correctas: ['A'], explicacion: '', tema_id: '' };

function PreguntasDelTest({ test, onCambio }) {
  const [preguntas, setPreguntas] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(false);
  const [form, setForm] = useState(PREGUNTA_VACIA);
  const [editandoId, setEditandoId] = useState(null);
  const [aviso, setAviso] = useState('');
  const formRef = useRef(null);

  const cargarPreguntas = useCallback(() => {
    apiJson(`/api/admin/preguntas?test_plantilla_id=${test.id}`)
      .then((d) => { setPreguntas(d); setError(false); setCargando(false); })
      .catch(() => { setError(true); setCargando(false); });
  }, [test.id]);
  useEffect(() => { cargarPreguntas(); }, [cargarPreguntas]);

  const cancelarEdicion = () => { setEditandoId(null); setForm(PREGUNTA_VACIA); setAviso(''); };

  const guardar = async (e) => {
    e.preventDefault();
    setAviso('');
    if (form.correctas.length === 0) { setAviso('Marca al menos una opción correcta.'); return; }
    const temaPregunta = form.tema_id && (test.tema_ids || []).includes(Number(form.tema_id))
      ? Number(form.tema_id)
      : test.tema_id;
    const cuerpo = {
      enunciado: form.enunciado,
      opcion_a: form.opcion_a, opcion_b: form.opcion_b, opcion_c: form.opcion_c, opcion_d: form.opcion_d,
      explicacion: form.explicacion,
      respuesta_correcta: [...form.correctas].sort().join(''),
      tema_id: temaPregunta,
      test_plantilla_id: test.id,
    };
    try {
      if (editandoId) {
        await apiJson(`/api/admin/preguntas/${editandoId}`, { method: 'PUT', body: JSON.stringify(cuerpo) });
      } else {
        await apiJson('/api/admin/preguntas', { method: 'POST', body: JSON.stringify(cuerpo) });
      }
      cancelarEdicion();
      cargarPreguntas();
      onCambio?.();
    } catch (err) { setAviso(err.message); }
  };

  const empezarEdicion = (p) => {
    setEditandoId(p.id);
    setForm({
      enunciado: p.enunciado || '',
      opcion_a: p.opcion_a || '', opcion_b: p.opcion_b || '', opcion_c: p.opcion_c || '', opcion_d: p.opcion_d || '',
      correctas: p.respuestas_correctas?.length ? p.respuestas_correctas : ['A'],
      explicacion: p.explicacion || '',
      tema_id: p.tema_id || '',
    });
    setAviso('');
    formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  const borrar = async (id) => {
    if (!window.confirm('¿Eliminar esta pregunta?')) return;
    try {
      await apiJson(`/api/admin/preguntas/${id}`, { method: 'DELETE' });
      if (editandoId === id) cancelarEdicion();
      cargarPreguntas();
      onCambio?.();
    } catch (err) { setAviso(err.message); }
  };

  const set = (campo) => (e) => setForm({ ...form, [campo]: e.target.value });
  const toggleCorrecta = (letra) => setForm((f) => ({
    ...f,
    correctas: f.correctas.includes(letra) ? f.correctas.filter((l) => l !== letra) : [...f.correctas, letra],
  }));
  const nombreTema = (id) => (test.temas || []).find((t) => t.id === id)?.nombre;

  return (
    <div className="space-y-4">
      <h4 className="font-semibold text-gray-700 text-sm px-1">Preguntas del test ({preguntas.length})</h4>

      <form ref={formRef} onSubmit={guardar} className="bg-white border border-gray-100 rounded-2xl p-4 sm:p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h4 className="font-semibold text-gray-700">{editandoId ? 'Editar pregunta' : 'Nueva pregunta'}</h4>
          {editandoId && <button type="button" onClick={cancelarEdicion} className="text-sm text-gray-500 hover:underline cursor-pointer">Cancelar edición</button>}
        </div>

        {test.temas?.length > 1 && (
          <label className="flex flex-col sm:flex-row sm:items-center gap-2 text-sm text-gray-500">
            Tema de la pregunta:
            <select value={form.tema_id || test.tema_id} onChange={set('tema_id')}
              className="flex-1 px-3 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500">
              {test.temas.map((t) => <option key={t.id} value={t.id}>{t.nombre}</option>)}
            </select>
          </label>
        )}

        <textarea value={form.enunciado} onChange={set('enunciado')} required placeholder="Enunciado"
          className="w-full px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" rows={2} />

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {['a', 'b', 'c', 'd'].map((l) => (
            <div key={l} className="flex items-center gap-2">
              <label className={`shrink-0 w-16 flex items-center gap-1.5 px-2 py-2 rounded-lg border cursor-pointer text-sm font-medium ${form.correctas.includes(l.toUpperCase()) ? 'bg-green-50 border-green-400 text-green-700' : 'bg-gray-50 border-gray-200 text-gray-500'}`}>
                <input type="checkbox" checked={form.correctas.includes(l.toUpperCase())} onChange={() => toggleCorrecta(l.toUpperCase())} />
                {l.toUpperCase()}
              </label>
              <input value={form[`opcion_${l}`]} onChange={set(`opcion_${l}`)} required placeholder={`Opción ${l.toUpperCase()}`}
                className="flex-1 min-w-0 px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
            </div>
          ))}
        </div>
        <p className="text-xs text-gray-400">Marca la casilla de cada opción correcta. Puede haber <strong>más de una</strong>.</p>

        <div className="flex flex-col sm:flex-row gap-3">
          <input value={form.explicacion} onChange={set('explicacion')} placeholder="Explicación (opcional)"
            className="flex-1 px-4 py-2 rounded-xl bg-gray-50 border border-gray-200 outline-none focus:ring-2 focus:ring-orange-500" />
          <button className="px-5 py-2 bg-orange-500 hover:bg-orange-600 text-white font-medium rounded-xl cursor-pointer">
            {editandoId ? 'Guardar cambios' : 'Añadir pregunta'}
          </button>
        </div>
        {aviso && <p className="text-sm text-red-600">{aviso}</p>}
      </form>

      <div className="bg-white border border-gray-100 rounded-2xl divide-y divide-gray-100">
        {cargando ? <Cargando texto="Cargando preguntas..." className="py-6" /> :
          error ? <MensajeError texto="No se pudieron cargar las preguntas." onReintentar={() => { setCargando(true); cargarPreguntas(); }} /> :
          preguntas.length === 0 ? <p className="p-5 text-sm text-gray-400">Este test todavía no tiene preguntas.</p> :
          preguntas.map((p, i) => (
            <div key={p.id} className={`p-4 flex justify-between items-start gap-3 ${editandoId === p.id ? 'bg-orange-50' : ''}`}>
              <div className="min-w-0">
                <p className="text-gray-800"><span className="text-gray-400 mr-1">{i + 1}.</span>{p.enunciado}</p>
                <p className="text-xs text-gray-400 mt-1">
                  Correcta{(p.respuestas_correctas?.length || 0) > 1 ? 's' : ''}: {(p.respuestas_correctas || []).join(', ') || p.respuesta_correcta}
                  {test.temas?.length > 1 && nombreTema(p.tema_id) ? ` · ${nombreTema(p.tema_id)}` : ''} · ID {p.id}
                </p>
              </div>
              <div className="flex gap-2 shrink-0">
                <button onClick={() => empezarEdicion(p)} className="text-sm text-orange-600 hover:bg-orange-50 px-3 py-1.5 rounded-lg cursor-pointer">Editar</button>
                <button onClick={() => borrar(p.id)} className="text-sm text-red-600 hover:bg-red-50 px-3 py-1.5 rounded-lg cursor-pointer">Eliminar</button>
              </div>
            </div>
          ))}
      </div>
    </div>
  );
}

// ==========================================
// Sección: USUARIOS (solo superadmin)
// ==========================================
function UsuariosSection() {
  const [usuarios, setUsuarios] = useState([]);
  const [cursos, setCursos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(false);
  const [aviso, setAviso] = useState('');
  const [borrando, setBorrando] = useState(null);   // usuario cuya eliminación se confirma
  const [emailConfirmacion, setEmailConfirmacion] = useState('');
  const [filtro, setFiltro] = useState('');
  const [temporal, setTemporal] = useState(null);   // { email, contrasena } a mostrar UNA vez
  const [verAlta, setVerAlta] = useState(false);
  const [alta, setAlta] = useState({ nombre: '', email: '', rol: 'admin', curso_ids: [] });
  const { usuario: yo } = useAuth();

  const cargar = useCallback(() => {
    Promise.all([apiJson('/api/admin/usuarios'), apiJson('/api/admin/cursos')])
      .then(([u, c]) => { setUsuarios(u); setCursos(c); setError(false); setCargando(false); })
      .catch(() => { setError(true); setCargando(false); });
  }, []);
  useEffect(() => { cargar(); }, [cargar]);
  const reintentar = () => { setCargando(true); setError(false); cargar(); };

  const cambiarRol = async (id, rol) => {
    setAviso('');
    try { await apiJson(`/api/admin/usuarios/${id}/rol`, { method: 'PUT', body: JSON.stringify({ rol }) }); cargar(); }
    catch (err) { setAviso(err.message); }
  };

  const cambiarCursos = async (id, seleccion) => {
    setAviso('');
    const curso_ids = Array.from(seleccion).map((o) => Number(o.value));
    try { await apiJson(`/api/admin/usuarios/${id}/cursos`, { method: 'PUT', body: JSON.stringify({ curso_ids }) }); cargar(); }
    catch (err) { setAviso(err.message); }
  };

  // RGPD: supresión definitiva de la cuenta y su historial
  const suprimir = async () => {
    setAviso('');
    try {
      const res = await apiJson(
        `/api/admin/usuarios/${borrando.id}?confirmar_email=${encodeURIComponent(emailConfirmacion.trim())}`,
        { method: 'DELETE' },
      );
      setBorrando(null);
      setEmailConfirmacion('');
      setAviso(res.mensaje);
      cargar();
    } catch (err) { setAviso(err.message); }
  };

  // Alta de profesorado con contraseña temporal (el registro público está cerrado)
  const crearCuenta = async (e) => {
    e.preventDefault();
    setAviso('');
    try {
      const res = await apiJson('/api/admin/usuarios', { method: 'POST', body: JSON.stringify(alta), reintentar: false });
      setTemporal({ email: res.email, contrasena: res.contrasena_temporal, nueva: true });
      setAlta({ nombre: '', email: '', rol: 'admin', curso_ids: [] });
      setVerAlta(false);
      cargar();
    } catch (err) { setAviso(err.message); }
  };

  const contrasenaTemporal = async (u) => {
    if (!window.confirm(`¿Generar una contraseña temporal para ${u.email}? La actual dejará de funcionar y se cerrará su sesión.`)) return;
    setAviso('');
    try {
      const res = await apiJson(`/api/admin/usuarios/${u.id}/contrasena-temporal`, { method: 'POST', reintentar: false });
      setTemporal({ email: res.email, contrasena: res.contrasena_temporal });
      cargar();
    } catch (err) { setAviso(err.message); }
  };

  // RGPD (acceso / portabilidad): descarga de todos sus datos en JSON
  const descargarDatos = async (u) => {
    setAviso('');
    try {
      const r = await apiFetch(`/api/admin/usuarios/${u.id}/datos`);
      if (!r.ok) throw new Error('No se pudieron descargar sus datos.');
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = `datos_${(u.email || 'usuario').split('@')[0]}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (err) { setAviso(err.message); }
  };

  const copiar = async (texto) => {
    try { await navigator.clipboard.writeText(texto); setAviso('Contraseña copiada.'); }
    catch { setAviso('No se pudo copiar: selecciónala y cópiala a mano.'); }
  };

  if (cargando) return <Cargando texto="Cargando usuarios..." className="py-12" />;
  if (error) return <MensajeError texto="No se pudieron cargar los usuarios." onReintentar={reintentar} />;

  const texto = filtro.trim().toLowerCase();
  const visibles = texto
    ? usuarios.filter((u) => `${u.nombre} ${u.email}`.toLowerCase().includes(texto))
    : usuarios;

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500">
        Los cursos son los que un <strong>administrador</strong> gestiona, o en los que un <strong>estudiante</strong> está matriculado.
        El <strong>superadministrador</strong> accede a todos sin asignación.
        Los alumnos marcados como <strong>Access</strong> reciben sus cursos de la sincronización: un cambio manual aquí se
        sustituirá en la siguiente sincronización o cuando vuelvan a entrar.
      </p>
      {aviso && <p role="status" className="text-sm text-gray-700 bg-gray-50 border border-gray-200 rounded-xl px-4 py-2">{aviso}</p>}

      <div className="bg-white border border-gray-100 rounded-2xl shadow-sm">
        <button onClick={() => setVerAlta((v) => !v)} aria-expanded={verAlta}
          className="w-full p-4 flex justify-between items-center text-left cursor-pointer">
          <span className="font-medium text-gray-800">＋ Dar de alta a un profesor (con contraseña)</span>
          <span className="text-gray-400 text-sm">{verAlta ? '▲' : '▼'}</span>
        </button>
        {verAlta && (
          <form onSubmit={crearCuenta} className="px-4 pb-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input required value={alta.nombre} onChange={(e) => setAlta({ ...alta, nombre: e.target.value })} placeholder="Nombre y apellidos"
              className="px-3 py-2 rounded-xl bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500" />
            <input required type="email" value={alta.email} onChange={(e) => setAlta({ ...alta, email: e.target.value })} placeholder={`correo@${DOMINIO_PERMITIDO}`}
              className="px-3 py-2 rounded-xl bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500" />
            <select value={alta.rol} onChange={(e) => setAlta({ ...alta, rol: e.target.value })}
              className="px-3 py-2 rounded-xl bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500">
              <option value="admin">{ETIQUETA_ROL.admin}</option>
              <option value="superadmin">{ETIQUETA_ROL.superadmin}</option>
              <option value="estudiante">Estudiante (solo cuentas de prueba/demo)</option>
            </select>
            <select multiple value={alta.curso_ids.map(String)} title="Ctrl/Cmd + clic para seleccionar varios"
              onChange={(e) => setAlta({ ...alta, curso_ids: Array.from(e.target.selectedOptions).map((o) => Number(o.value)) })}
              size={Math.min(Math.max(cursos.length, 2), 4)}
              className="px-3 py-1.5 rounded-xl bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500">
              {cursos.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
            </select>
            <p className="sm:col-span-2 text-xs text-gray-500">
              Se genera una <strong>contraseña temporal</strong> que verás una sola vez: pásasela al profesor por un canal privado.
              Al entrar por primera vez tendrá que cambiarla.
            </p>
            <button className="sm:col-span-2 px-5 py-2 bg-orange-500 hover:bg-orange-600 text-white font-medium rounded-xl cursor-pointer">Crear cuenta</button>
          </form>
        )}
      </div>

      {temporal && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="titulo-temporal">
          <div className="bg-white rounded-3xl p-6 max-w-md w-full shadow-xl">
            <h3 id="titulo-temporal" className="text-lg font-bold text-gray-800">
              {temporal.nueva ? 'Cuenta creada' : 'Contraseña temporal generada'}
            </h3>
            <p className="text-sm text-gray-600 mt-2">Contraseña temporal de <strong className="break-all">{temporal.email}</strong>:</p>
            <p className="mt-3 font-mono text-xl tracking-wider text-center bg-gray-50 border border-gray-200 rounded-xl py-3 select-all">{temporal.contrasena}</p>
            <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mt-3">
              Apúntala ahora: no se volverá a mostrar. Envíasela por un canal privado; al entrar tendrá que cambiarla.
            </p>
            <div className="flex flex-col-reverse sm:flex-row gap-3 mt-5">
              <button onClick={() => setTemporal(null)} className="flex-1 py-2.5 rounded-xl border border-gray-200 text-gray-600 font-medium cursor-pointer">Cerrar</button>
              <button onClick={() => copiar(temporal.contrasena)} className="flex-1 py-2.5 rounded-xl bg-orange-500 hover:bg-orange-600 text-white font-semibold cursor-pointer">Copiar</button>
            </div>
          </div>
        </div>
      )}

      <input type="search" value={filtro} onChange={(e) => setFiltro(e.target.value)}
        placeholder="Buscar por nombre o correo…" aria-label="Buscar usuarios"
        className="w-full px-4 py-2 rounded-xl bg-white border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500" />

      {borrando && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="titulo-suprimir">
          <div className="bg-white rounded-3xl p-6 max-w-md w-full shadow-xl">
            <h3 id="titulo-suprimir" className="text-lg font-bold text-gray-800">Eliminar cuenta definitivamente</h3>
            <p className="text-sm text-gray-600 mt-2">
              Se borrarán la cuenta de <strong>{borrando.nombre}</strong> y <strong>todo su historial</strong>
              (tests, respuestas, fallos, uso de la IA y matrículas del Access). <strong>No se puede deshacer.</strong>
            </p>
            {borrando.gestionado_access && (
              <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mt-3">
                Este alumno viene del Access: dale también de baja allí o volverá a aparecer en la próxima sincronización.
              </p>
            )}
            <label className="block text-sm text-gray-600 mt-4">
              Para confirmar, escribe su correo: <span className="font-mono text-gray-800 break-all">{borrando.email}</span>
              <input value={emailConfirmacion} onChange={(e) => setEmailConfirmacion(e.target.value)} autoFocus
                className="mt-2 w-full px-3 py-2 rounded-lg border border-gray-200 outline-none focus:ring-2 focus:ring-red-400" />
            </label>
            <div className="flex flex-col-reverse sm:flex-row gap-3 mt-5">
              <button onClick={() => { setBorrando(null); setEmailConfirmacion(''); }} className="flex-1 py-2.5 rounded-xl border border-gray-200 text-gray-600 font-medium cursor-pointer">Cancelar</button>
              <button onClick={suprimir} disabled={emailConfirmacion.trim().toLowerCase() !== (borrando.email || '').toLowerCase()}
                className="flex-1 py-2.5 rounded-xl bg-red-600 hover:bg-red-700 text-white font-semibold cursor-pointer disabled:bg-gray-200 disabled:text-gray-400 disabled:cursor-not-allowed">
                Eliminar definitivamente
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="bg-white border border-gray-100 rounded-2xl shadow-sm divide-y divide-gray-100">
        {visibles.map((u) => (
          <div key={u.id} className="p-4 flex flex-col lg:flex-row lg:items-center gap-3">
            <div className="min-w-0 flex-1">
              <p className="font-medium text-gray-800 truncate">
                {u.nombre}
                {u.gestionado_access && <span className="ml-2 text-[11px] font-semibold text-orange-700 bg-orange-50 px-2 py-0.5 rounded-full" title="Sus cursos los controla la sincronización con el Access">Access</span>}
              </p>
              <p className="text-xs text-gray-400 truncate">
                {u.email}
                {u.debe_cambiar_contrasena && <span className="ml-2 text-amber-700">· pendiente de cambiar la contraseña temporal</span>}
              </p>
            </div>

            <select value={u.rol} onChange={(e) => cambiarRol(u.id, e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500">
              {Object.entries(ETIQUETA_ROL).map(([valor, etiqueta]) => (
                <option key={valor} value={valor}>{etiqueta}</option>
              ))}
            </select>

            {u.rol !== 'superadmin' && (
              <select
                multiple
                value={u.cursos.map((c) => String(c.id))}
                onChange={(e) => cambiarCursos(u.id, e.target.selectedOptions)}
                title="Ctrl/Cmd + clic para seleccionar varios"
                className="px-3 py-1.5 rounded-lg bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500 min-w-[12rem]"
                size={Math.min(Math.max(cursos.length, 2), 4)}
              >
                {cursos.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
              </select>
            )}

            <div className="flex flex-wrap gap-2 shrink-0">
              {u.id !== yo?.usuario_id && (u.rol !== 'estudiante' || u.tiene_contrasena) && (
                <button onClick={() => contrasenaTemporal(u)} title="Generar una contraseña temporal (p. ej. si la ha olvidado)"
                  className="text-xs text-gray-700 hover:bg-gray-50 border border-gray-200 px-3 py-1.5 rounded-lg cursor-pointer">
                  🔑 Contraseña temporal
                </button>
              )}
              <button onClick={() => descargarDatos(u)} title="Descargar todos sus datos en JSON (RGPD: derecho de acceso y portabilidad)"
                className="text-xs text-gray-700 hover:bg-gray-50 border border-gray-200 px-3 py-1.5 rounded-lg cursor-pointer">
                ⬇ Datos
              </button>
            {u.id !== yo?.usuario_id && (
              <button onClick={() => { setBorrando(u); setEmailConfirmacion(''); }}
                title="Eliminar la cuenta y todo su historial (RGPD)"
                className="text-xs text-red-600 hover:bg-red-50 border border-red-100 px-3 py-1.5 rounded-lg cursor-pointer shrink-0">
                Eliminar
              </button>
            )}
            </div>
          </div>
        ))}
        {visibles.length === 0 && <p className="p-4 text-sm text-gray-400">Ningún usuario coincide con la búsqueda.</p>}
      </div>
    </div>
  );
}

// ==========================================
// Sección: RANKING (vista completa para el profesorado)
// ==========================================
function RankingSection() {
  const [cursos, setCursos] = useState([]);
  const [cursoId, setCursoId] = useState('');
  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');

  const pedirRanking = (id) =>
    apiJson(`/api/ranking/clase?curso_id=${id}&completo=true`)
      .then((d) => { setDatos(d); setError(''); })
      .catch((e) => setError(e.message))
      .finally(() => setCargando(false));

  useEffect(() => {
    apiJson('/api/admin/cursos')
      .then((lista) => {
        setCursos(lista);
        if (!lista.length) { setCargando(false); return; }
        setCursoId(String(lista[0].id));
        return pedirRanking(lista[0].id);
      })
      .catch((e) => { setError(e.message); setCargando(false); });
  }, []);

  const cargar = (id) => {
    if (!id) return;
    setCargando(true);
    setError('');
    pedirRanking(id);
  };

  const elegirCurso = (id) => {
    setCursoId(id);
    cargar(id);
  };

  return (
    <div className="bg-white border border-gray-100 rounded-2xl p-6 shadow-sm space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-gray-700 font-medium">Ranking completo por curso</p>
          <p className="text-xs text-gray-400 mt-1">
            Puntos: suma del mejor % de aciertos de cada test del banco (máx. 100 por test). No cuentan los tests personalizados ni el profesorado.
            Se calcula solo con los resultados guardados, así que no hace falta mantenerlo.
          </p>
        </div>
        {cursos.length > 0 && (
          <select value={cursoId} onChange={(e) => elegirCurso(e.target.value)}
            className="px-3 py-2 rounded-xl bg-gray-50 border border-gray-200 text-sm outline-none focus:ring-2 focus:ring-orange-500">
            {cursos.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select>
        )}
      </div>

      {cargando && <Cargando texto="Calculando ranking..." className="py-6" />}
      {!cargando && error && <MensajeError texto={error} onReintentar={() => cargar(cursoId)} />}
      {!cargando && !error && cursos.length === 0 && <p className="text-sm text-gray-400">No tienes cursos asignados.</p>}
      {!cargando && !error && datos && (
        datos.lideres.length === 0 ? (
          <p className="text-sm text-gray-400 italic">Ningún alumno de este curso ha hecho todavía tests del banco.</p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-gray-100">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-gray-500">
                <tr>
                  <th className="px-4 py-2 text-left font-medium">Puesto</th>
                  <th className="px-4 py-2 text-left font-medium">Alumno</th>
                  <th className="px-4 py-2 text-right font-medium">Tests</th>
                  <th className="px-4 py-2 text-right font-medium">Puntos</th>
                </tr>
              </thead>
              <tbody>
                {datos.lideres.map((l) => (
                  <tr key={`${l.posicion}-${l.nombre}`} className="border-t border-gray-100">
                    <td className="px-4 py-2 font-semibold text-gray-600">{l.posicion}º</td>
                    <td className="px-4 py-2 text-gray-700">
                      {l.nombre}
                      {l.oculto && <span className="ml-2 text-[11px] text-gray-500 bg-gray-100 px-2 py-0.5 rounded-full" title="Ha elegido no aparecer en el ranking de sus compañeros">oculto a la clase</span>}
                    </td>
                    <td className="px-4 py-2 text-right text-gray-500">{l.tests}</td>
                    <td className="px-4 py-2 text-right font-semibold text-orange-600">{l.puntos}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}
    </div>
  );
}

// ==========================================
// PÁGINA PRINCIPAL
// ==========================================
export default function Admin() {
  useTituloPagina('Panel de administración');
  const navigate = useNavigate();
  const { usuario } = useAuth();
  const esSuperadmin = usuario?.rol === 'superadmin';

  const tabs = esSuperadmin
    ? ['Métricas', 'Cursos', 'Temas', 'Tests', 'Erratas', 'Usuarios', 'Alumnos (Access)', 'Ranking']
    : ['Métricas', 'Temas', 'Tests', 'Erratas', 'Ranking'];
  const [tab, setTab] = useState('Métricas');

  const misCursos = usuario?.cursos || [];

  return (
    <div className="min-h-screen bg-gray-50 p-4 sm:p-6 lg:p-8 font-sans">
      <div className="max-w-5xl mx-auto">
        <header className="mb-6 flex flex-wrap justify-between items-center gap-3">
          <div>
            <h1 className="text-2xl sm:text-3xl font-light text-gray-900">
              Panel de <span className="font-semibold text-orange-500">administración</span>
            </h1>
            <p className="text-gray-500 text-sm mt-1">
              {usuario?.nombre} · {ETIQUETA_ROL[usuario?.rol] || usuario?.rol}
              {!esSuperadmin && misCursos.length > 0 && ` · ${misCursos.map((c) => c.nombre).join(', ')}`}
            </p>
          </div>
          <button onClick={() => navigate('/')} className="text-sm bg-gray-100 text-gray-600 px-4 py-2 rounded-xl hover:bg-gray-200 cursor-pointer">← Volver</button>
        </header>

        {!esSuperadmin && misCursos.length === 0 && (
          <div className="mb-6 bg-amber-50 text-amber-700 p-4 rounded-xl text-sm">
            Todavía no tienes cursos asignados. Pide a un superadministrador que te asigne los tuyos para poder gestionar su temario.
          </div>
        )}

        <nav className="flex flex-wrap gap-2 mb-6">
          {tabs.map((t) => (
            <button key={t} onClick={() => setTab(t)}
              className={`px-4 py-2 rounded-xl text-sm font-medium cursor-pointer transition-colors ${tab === t ? 'bg-orange-500 text-white' : 'bg-white text-gray-600 border border-gray-200 hover:border-orange-300'}`}>
              {t}
            </button>
          ))}
        </nav>

        {tab === 'Métricas' && <MetricasSection />}
        {tab === 'Cursos' && esSuperadmin && <CursosSection />}
        {tab === 'Temas' && <TemasSection />}
        {tab === 'Tests' && <TestsSection />}
        {tab === 'Erratas' && <ErratasSection />}
        {tab === 'Usuarios' && esSuperadmin && <UsuariosSection />}
        {tab === 'Alumnos (Access)' && esSuperadmin && <SincronizacionAccess />}
        {tab === 'Ranking' && <RankingSection />}
      </div>
    </div>
  );
}
