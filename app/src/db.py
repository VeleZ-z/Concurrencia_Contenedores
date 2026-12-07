from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Iterator

import psycopg2

from .config import Configuracion

logger = logging.getLogger(__name__)

MAX_INTENTOS = 30


def conectar(config: Configuracion, application_name: str):
    ultimo_error: Exception | None = None
    for intento in range(1, MAX_INTENTOS + 1):
        try:
            conn = psycopg2.connect(
                host=config.host,
                port=config.puerto,
                dbname=config.base_datos,
                user=config.usuario,
                password=config.contrasena,
                connect_timeout=5,
                application_name=application_name,
            )
            # La transacción se controla explícitamente para confirmar o revertir.
            conn.autocommit = False
            logger.info(
                "Conexión a PostgreSQL establecida (intento %s/%s)",
                intento,
                MAX_INTENTOS,
            )
            return conn
        except psycopg2.OperationalError as exc:
            # psycopg2 parte el error en varias líneas; se une para que el log sea una sola.
            detalle = " ".join(str(exc).split())
            # Un fallo de autenticación no se arregla reintentando; se falla de inmediato.
            if "password authentication failed" in detalle.lower():
                logger.error(
                    "PostgreSQL rechazó la autenticación; no se reintenta: %s", detalle
                )
                raise RuntimeError(
                    "PostgreSQL rechazó la autenticación"
                ) from exc

            ultimo_error = exc
            espera = min(2 ** (intento - 1), 10)
            logger.warning(
                "No se pudo conectar a PostgreSQL en %s:%s/%s "
                "(intento %s/%s): %s. Reintento en %ss",
                config.host,
                config.puerto,
                config.base_datos,
                intento,
                MAX_INTENTOS,
                detalle,
                espera,
            )
            if intento < MAX_INTENTOS:
                time.sleep(espera)
        except psycopg2.Error as exc:
            logger.error("Error no recuperable al conectar: %s", exc)
            raise

    raise RuntimeError(
        f"No se pudo conectar a PostgreSQL tras {MAX_INTENTOS} intentos"
    ) from ultimo_error


@contextmanager
def conexion(config: Configuracion, application_name: str) -> Iterator:
    conn = conectar(config, application_name)
    try:
        yield conn
    finally:
        conn.close()


def reclamar_lote(conn, batch_size: int) -> list[tuple[int, str]]:
    """Tx1: reserva hasta batch_size pendientes y los pasa a in_process en un UPDATE."""
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, description FROM input "
                "WHERE status = 'pending' "
                "ORDER BY id LIMIT %s "
                "FOR UPDATE SKIP LOCKED",
                (batch_size,),
            )
            filas = cur.fetchall()
            if not filas:
                return []
            ids = [fila[0] for fila in filas]
            cur.execute(
                "UPDATE input SET status = 'in_process' WHERE id = ANY(%s)",
                (ids,),
            )
    return filas


def guardar_resultado(
    conn, input_id: int, worker_identifier: str, resultado: str
) -> int:
    """Tx2 por fila: inserta el resultado y marca processed en el mismo commit."""
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO result (input_id, worker_identifier, result) "
                "VALUES (%s, %s, %s) RETURNING id",
                (input_id, worker_identifier, resultado),
            )
            result_id = cur.fetchone()[0]
            cur.execute(
                "UPDATE input SET status = 'processed' WHERE id = %s",
                (input_id,),
            )
    return result_id