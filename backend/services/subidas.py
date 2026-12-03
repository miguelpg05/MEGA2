"""Lectura acotada de archivos subidos (PDF, Excel/CSV).

Los endpoints de subida son `def` (no `async def`): FastAPI los ejecuta en el
threadpool y el trabajo síncrono (consultas, pypdf, importaciones) no bloquea el
event loop del resto de alumnos. Por eso se lee con `archivo.file.read()`.

Se leen como mucho `max_bytes + 1` bytes: así un archivo enorme no se carga en
memoria. OJO: Starlette ya ha recibido el multipart completo en un archivo temporal
(en disco a partir de 1 MB) antes de llegar aquí; esto NO limita lo que entra por la
red. Ese tope lo ponen el middleware de 413 de main.py (si hay Content-Length) y el
proxy de delante (Cloudflare/Render) para los cuerpos chunked.
"""
from fastapi import HTTPException, UploadFile


def leer_subida_acotada(archivo: UploadFile, max_bytes: int, mensaje: str) -> bytes:
    """Contenido del archivo, o 400 con `mensaje` si supera `max_bytes`."""
    contenido = archivo.file.read(max_bytes + 1)
    if len(contenido) > max_bytes:
        raise HTTPException(status_code=400, detail=mensaje)
    return contenido
