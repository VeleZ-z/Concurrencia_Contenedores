from __future__ import annotations

import fcntl
import os
import threading

_lock = threading.Lock()


def abrir(directorio: str, nombre: str) -> int:
    """Abre una sola vez el descriptor que compartirán los hilos del proceso."""
    ruta = os.path.join(directorio, nombre)
    return os.open(ruta, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)


def escribir(fd: int, linea: str) -> None:
    """Sección crítica mínima: lock de hilo, flock, un write completo y fsync."""
    datos = linea.encode("utf-8")
    # threading.Lock hace falta además de flock: flock pertenece a la open file
    # description y los hilos comparten el mismo descriptor, así que flock no
    # los serializa entre sí.
    with _lock:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            escritos = os.write(fd, datos)
            if escritos != len(datos):
                raise OSError(
                    f"escritura incompleta: {escritos} de {len(datos)} bytes"
                )
            # os.write no usa buffer de usuario, así que no hace falta flush();
            # fsync baja los datos al disco antes de liberar el lock.
            os.fsync(fd)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)


def cerrar(fd: int) -> None:
    os.close(fd)