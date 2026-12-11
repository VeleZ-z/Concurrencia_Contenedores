"""Demostración intencionalmente incorrecta; no es la ejecución de entrega."""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import db, processing
from .config import Configuracion, cargar_config

logger = logging.getLogger(__name__)


def configurar_logging_naive() -> None:
    formatter = logging.Formatter(
        fmt="%(asctime)s.%(msecs)03dZ | %(threadName)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    formatter.converter = time.gmtime
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def reclamar_sin_lock(conn, batch_size: int) -> list[tuple[int, str]]:
    """Lee pendientes sin locks y actualiza después; las carreras son esperadas."""
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, description FROM input "
                "WHERE status = 'pending' ORDER BY id LIMIT %s",
                (batch_size,),
            )
            filas = cur.fetchall()

    if not filas:
        return []

    # Solo amplía la ventana para que otros workers lean el mismo lote.
    # No es sincronización ni sustituye ningún lock.
    time.sleep(0.25)
    ids = [fila[0] for fila in filas]
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE input SET status = 'in_process' WHERE id = ANY(%s)",
                (ids,),
            )
    return filas


def guardar_sin_unicidad(
    conn, input_id: int, identificador: str, digest: str
) -> int:
    """Postgres asigna id; la demo no añade UNIQUE ni calcula identificadores."""
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO result (input_id, worker_identifier, result) "
                "VALUES (%s, %s, %s) RETURNING id",
                (input_id, identificador, digest),
            )
            result_id = cur.fetchone()[0]
            cur.execute(
                "UPDATE input SET status = 'processed' WHERE id = %s",
                (input_id,),
            )
    return result_id


def escribir_fragmentado(
    fd: int, identificador: str, input_id: int, digest: str
) -> None:
    """Escribe fragmentos sin mutex ni flock para exponer el intercalado."""
    marca = (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
    fragmentos = (
        f"{marca} | ",
        f"{identificador} | ",
        f"input={input_id} | ",
        f"{digest[:16]}\n",
    )
    for fragmento in fragmentos:
        datos = fragmento.encode("utf-8")
        escritos = os.write(fd, datos)
        if escritos != len(datos):
            raise OSError(f"escritura incompleta: {escritos} de {len(datos)} bytes")
        # La pausa mínima solo hace visible la carrera entre fragmentos.
        time.sleep(0.001)


def trabajar(config: Configuracion, fd: int, sufijo_hilo: str) -> list[int]:
    identificador = f"{config.id_worker}/{sufijo_hilo}"
    threading.current_thread().name = identificador
    logger.info("naive_thread_start | demo=intencionalmente_incorrecta")
    vacios = 0
    procesados: list[int] = []

    with db.conexion(config, identificador) as conn:
        while True:
            lote = reclamar_sin_lock(conn, config.tamano_lote)
            if not lote:
                vacios += 1
                logger.info("naive_batch_empty | consecutive=%s", vacios)
                if vacios >= config.consultas_vacias_para_salir:
                    break
                continue

            vacios = 0
            ids = [fila[0] for fila in lote]
            logger.info(
                "naive_batch_claimed | count=%s | ids=%s",
                len(lote),
                ",".join(str(i) for i in ids),
            )
            for input_id, description in lote:
                digest = processing.procesar(
                    description, config.retardo_min_ms, config.retardo_max_ms
                )
                result_id = guardar_sin_unicidad(conn, input_id, identificador, digest)
                escribir_fragmentado(fd, identificador, input_id, digest)
                procesados.append(input_id)
                logger.info(
                    "naive_row_saved | input_id=%s | result_id=%s",
                    input_id,
                    result_id,
                )

    if procesados:
        logger.info(
            "naive_done | count=%s | first=%s | last=%s",
            len(procesados),
            min(procesados),
            max(procesados),
        )
    else:
        logger.info("naive_done | count=0 | first=- | last=-")
    return procesados


def main() -> int:
    threading.current_thread().name = "naive/main"
    configurar_logging_naive()
    try:
        config = cargar_config()
    except ValueError as exc:
        logger.error("config_invalid | error=%s", " ".join(str(exc).split()))
        return 1

    threading.current_thread().name = f"{config.id_worker}/main"
    logger.info("naive_start | demo=solo_comparacion_no_entrega")
    fd = None
    fallo = False
    try:
        ruta = os.path.join(config.directorio_compartido, config.archivo_log)
        fd = os.open(ruta, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with ThreadPoolExecutor(max_workers=config.hilos_por_worker) as pool:
            futuros = [
                pool.submit(trabajar, config, fd, f"t{indice}")
                for indice in range(1, config.hilos_por_worker + 1)
            ]
            for futuro in futuros:
                try:
                    futuro.result()
                except Exception as exc:
                    logger.error("naive_abort | error=%s", " ".join(str(exc).split()))
                    fallo = True
    except Exception as exc:
        logger.error("naive_failed | error=%s", " ".join(str(exc).split()))
        return 1
    finally:
        if fd is not None:
            os.close(fd)

    return 1 if fallo else 0


if __name__ == "__main__":
    sys.exit(main())
