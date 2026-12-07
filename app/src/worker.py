from __future__ import annotations

import logging
import sys
import time

from . import db, processing
from .config import Configuracion, cargar_config

logger = logging.getLogger(__name__)

HILO = "t1"


def configurar_logging_worker(prefijo: str) -> None:
    # El init registra nivel y módulo; el worker necesita worker/hilo en cada línea
    # para poder separar procesos cuando haya varios contenedores.
    formatter = logging.Formatter(
        fmt=f"%(asctime)s.%(msecs)03dZ | {prefijo} | %(message)s",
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


def trabajar(config: Configuracion, identificador: str, sufijo_hilo: str) -> int:
    logger.info(
        "worker_start | thread=%s | batch_size=%s | delays_ms=%s-%s | empty_polls=%s",
        sufijo_hilo,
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
                    # Pausa corta para no sondear en vacío si otro worker aún trabaja.
                    time.sleep(0.3)
                    continue

                vacios = 0
                ids = [fila[0] for fila in lote]
                logger.info(
                    "batch_claimed | count=%s | ids=%s", len(lote), _ids_texto(ids)
                )

                for input_id, description in lote:
                    resultado = processing.procesar(
                        description, config.retardo_min_ms, config.retardo_max_ms
                    )
                    try:
                        result_id = db.guardar_resultado(
                            conn, input_id, identificador, resultado
                        )
                    except Exception as exc:
                        logger.error(
                            "row_failed | input_id=%s | error=%s",
                            input_id,
                            " ".join(str(exc).split()),
                        )
                        raise
                    procesados.append(input_id)
                    logger.info(
                        "row_saved | input_id=%s | result_id=%s", input_id, result_id
                    )
    except Exception as exc:
        logger.error("worker_failed | error=%s", " ".join(str(exc).split()))
        return 1

    logger.info(
        "worker_done | count=%s | ids=%s", len(procesados), _ids_texto(procesados)
    )
    return 0


def main() -> int:
    try:
        config = cargar_config()
    except ValueError as exc:
        logging.basicConfig(level=logging.ERROR)
        logger.error("config_invalid | error=%s", " ".join(str(exc).split()))
        return 1

    identificador = f"{config.id_worker}/{HILO}"
    configurar_logging_worker(identificador)
    return trabajar(config, identificador, HILO)


if __name__ == "__main__":
    sys.exit(main())