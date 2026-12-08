from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from . import db
from .config import cargar_config, configurar_logging

logger = logging.getLogger(__name__)

SQL_DIR = Path("/app/sql")
SCHEMA_FILE = SQL_DIR / "01_schema.sql"
SEED_FILE = SQL_DIR / "02_seed.sql"


def _contar_input(cur) -> int:
    cur.execute("SELECT COUNT(*) FROM input")
    return cur.fetchone()[0]


def main() -> int:
    configurar_logging()
    # Compose solo usa root para chown; este registro demuestra el UID efectivo.
    logger.info(
        "init_identity | uid=%s | gid=%s | groups=%s",
        os.getuid(),
        os.getgid(),
        os.getgroups(),
    )
    try:
        config = cargar_config()
    except ValueError as exc:
        # Sin traza: un error de configuración debe leerse en una sola línea.
        logger.error("Configuración inválida: %s", exc)
        return 1
    schema_sql = SCHEMA_FILE.read_text(encoding="utf-8")
    # El archivo usa :seed_rows para psql; aquí se convierte en parámetro enlazado.
    seed_sql = SEED_FILE.read_text(encoding="utf-8").replace(":seed_rows", "%s")

    try:
        # with conn confirma o revierte, pero no cierra la conexión;
        # de cerrarla se encarga db.conexion.
        with db.conexion(config, "lab_init") as conn:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(schema_sql)
                    antes = _contar_input(cur)
                    if antes == 0:
                        cur.execute(seed_sql, (config.filas_seed,))
                    else:
                        # El WHERE NOT EXISTS del SQL queda como segunda defensa.
                        logger.info("seed omitido: input ya tenía %s filas", antes)
                    despues = _contar_input(cur)
            logger.info(
                "init completado: input antes=%s, después=%s, SEED_ROWS=%s",
                antes,
                despues,
                config.filas_seed,
            )
    except Exception:
        logger.exception("Falló la inicialización")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())