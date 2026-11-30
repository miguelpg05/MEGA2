import { useEffect } from 'react';
import { NOMBRE_APP } from '../config';

const BASE = NOMBRE_APP;

// Título de la pestaña del navegador: «Pantalla · Academia MEGA».
export function useTituloPagina(titulo) {
  useEffect(() => {
    document.title = titulo ? `${titulo} · ${BASE}` : `${BASE} · Plataforma`;
  }, [titulo]);
}
