from __future__ import annotations

import logging
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import db, processing, shared_log
from .config import Configuracion, cargar_config

logger = logging.getLogger(__name__)


def configurar_logging_worker() -> None:
    # %(threadName)s pone worker/hilo en cada línea; el nombre se asigna por hilo.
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


def _ids_texto(ids: list[int]) -> str:
    return ",".join(str(i) for i in ids)


def _linea_resultado(identificador: str, input_id: int, digest: str) -> str:
    marca = (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
    return f"{marca} | {identificador} | input={input_id} | {digest[:16]}\n"


def _resumen(procesados: list[int]) -> str:
    # min/max y no primero/último de la lista: al combinar hilos el orden de
    # concatenación no dice nada, y el resumen debe describir el rango real.
    primero = min(procesados) if procesados else "-"
    ultimo = max(procesados) if procesados else "-"
    return f"count={len(procesados)} | first={primero} | last={ultimo}"


def trabajar(config: Configuracion, fd: int, sufijo_hilo: str) -> list[int]:
    identificador = f"{config.id_worker}/{sufijo_hilo}"
    threading.current_thread().name = identificador
    logger.info(
        "worker_start | batch_size=%s | delays_ms=%s-%s | empty_polls=%s",
        config.tamano_lote,
        config.retardo_min_ms,
        config.retardo_max_ms,
        config.consultas_vacias_para_salir,
    )

    vacios = 0
    procesados: list[int] = []
    try:
        with db.conexion(config, identificador) as conn:
            while True:
                lote = db.reclamar_lote(conn, config.tamano_lote)
                if not lote:
                    vacios += 1
                    logger.info("batch_empty | consecutive=%s", vacios)
                    if vacios >= config.consultas_vacias_para_salir:
                        break
                    continue

                vacios = 0
                ids = [fila[0] for fila in lote]
                logger.info(
                    "batch_claimed | count=%s | ids=%s", len(lote), _ids_texto(ids)
                )

                for input_id, description in lote:
                    digest = processing.procesar(
                        description, config.retardo_min_ms, config.retardo_max_ms
                    )
                    try:
                        result_id = db.guardar_resultado(
                            conn, input_id, identificador, digest
                        )
                    except Exception as exc:
                        logger.error(
                            "row_failed | input_id=%s | error=%s",
                            input_id,
                            " ".join(str(exc).split()),
                        )
                        raise
                    # La escritura va después del commit de Tx2.
                    shared_log.escribir(
                        fd, _linea_resultado(identificador, input_id, digest)
                    )
                    procesados.append(input_id)
                    logger.info(
                        "row_saved | input_id=%s | result_id=%s", input_id, result_id
                    )
    except Exception as exc:
        logger.error("worker_failed | error=%s", " ".join(str(exc).split()))
        raise

    logger.info("worker_done | %s", _resumen(procesados))
    return procesados


def main() -> int:
    # Se fija el nombre y el formato antes de validar: así incluso el error de
    # configuración sale con el mismo formato y con worker/hilo identificable.
    threading.current_thread().name = "worker/main"
    configurar_logging_worker()
    try:
        config = cargar_config()
    except ValueError as exc:
        logger.error("config_invalid | error=%s", " ".join(str(exc).split()))
        return 1

    threading.current_thread().name = f"{config.id_worker}/main"
    logger.info(
        "worker_start | threads=%s | batch_size=%s | delays_ms=%s-%s | empty_polls=%s",
        config.hilos_por_worker,
        config.tamano_lote,
        config.retardo_min_ms,
        config.retardo_max_ms,
        config.consultas_vacias_para_salir,
    )

    fd = None
    resultados: list[list[int]] = []
    fallo = False
    try:
        fd = shared_log.abrir(config.directorio_compartido, config.archivo_log)
        with ThreadPoolExecutor(max_workers=config.hilos_por_worker) as pool:
            futuros = [
                pool.submit(trabajar, config, fd, f"t{indice}")
                for indice in range(1, config.hilos_por_worker + 1)
            ]
            for futuro in futuros:
                try:
                    resultados.append(futuro.result())
                except Exception as exc:
                    logger.error(
                        "worker_abort | error=%s", " ".join(str(exc).split())
                    )
                    fallo = True
    except Exception as exc:
        logger.error("worker_failed | error=%s", " ".join(str(exc).split()))
        return 1
    finally:
        if fd is not None:
            shared_log.cerrar(fd)

    if fallo:
        return 1

    todos = [input_id for lista in resultados for input_id in lista]
    logger.info("worker_done | %s", _resumen(todos))
    return 0


if __name__ == "__main__":
    sys.exit(main())