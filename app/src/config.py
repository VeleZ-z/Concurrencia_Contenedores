from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Configuracion:
    base_datos: str
    usuario: str
    contrasena: str = field(repr=False)
    host: str
    puerto: int
    id_worker: str
    modo_worker: str
    hilos_por_worker: int
    tamano_lote: int
    retardo_min_ms: int
    retardo_max_ms: int
    filas_seed: int
    directorio_compartido: str
    archivo_log: str
    consultas_vacias_para_salir: int


def _env(nombre: str, default: str) -> str:
    valor = os.getenv(nombre, default)
    if valor.strip() == "":
        raise ValueError(f"Falta la variable de entorno {nombre}")
    return valor


def _env_requerido(nombre: str) -> str:
    valor = os.getenv(nombre)
    if valor is None or valor.strip() == "":
        raise ValueError(f"Falta la variable de entorno obligatoria {nombre}")
    return valor


def _entero_env(nombre: str, default: str) -> int:
    crudo = _env(nombre, default)
    try:
        return int(crudo)
    except ValueError as exc:
        raise ValueError(f"{nombre} debe ser un entero, recibido: {crudo!r}") from exc


def _validar(config: Configuracion) -> None:
    if config.tamano_lote < 1:
        raise ValueError("BATCH_SIZE debe ser >= 1")
    if config.hilos_por_worker < 1:
        raise ValueError("THREADS_PER_WORKER debe ser >= 1")
    if config.filas_seed < 1:
        raise ValueError("SEED_ROWS debe ser >= 1")
    if config.consultas_vacias_para_salir < 1:
        raise ValueError("EMPTY_POLLS_BEFORE_EXIT debe ser >= 1")
    if not (0 <= config.retardo_min_ms <= config.retardo_max_ms):
        raise ValueError(
            "Debe cumplirse 0 <= PROCESS_DELAY_MS_MIN <= PROCESS_DELAY_MS_MAX"
        )
    if config.modo_worker not in {"safe", "naive"}:
        raise ValueError("WORKER_MODE debe ser 'safe' o 'naive'")

    if not config.archivo_log.strip():
        raise ValueError("SHARED_LOG_FILE no puede estar vacío")
    ruta_log = Path(config.archivo_log)
    if ruta_log.is_absolute() or ".." in ruta_log.parts:
        raise ValueError("SHARED_LOG_FILE no puede ser absoluto ni contener '..'")


def cargar_config() -> Configuracion:
    config = Configuracion(
        base_datos=_env("POSTGRES_DB", "concurrencia"),
        usuario=_env("POSTGRES_USER", "lab_user"),
        contrasena=_env_requerido("POSTGRES_PASSWORD"),
        host=_env("DB_HOST", "db"),
        puerto=_entero_env("DB_PORT", "5432"),
        id_worker=_env("WORKER_ID", "worker-1"),
        modo_worker=_env("WORKER_MODE", "safe"),
        hilos_por_worker=_entero_env("THREADS_PER_WORKER", "2"),
        tamano_lote=_entero_env("BATCH_SIZE", "3"),
        retardo_min_ms=_entero_env("PROCESS_DELAY_MS_MIN", "200"),
        retardo_max_ms=_entero_env("PROCESS_DELAY_MS_MAX", "600"),
        filas_seed=_entero_env("SEED_ROWS", "200"),
        directorio_compartido=_env("SHARED_DIR", "/shared"),
        archivo_log=_env("SHARED_LOG_FILE", "resultados.log"),
        consultas_vacias_para_salir=_entero_env("EMPTY_POLLS_BEFORE_EXIT", "2"),
    )
    _validar(config)
    return config


def configurar_logging(nivel: int = logging.INFO) -> None:
    # Formato único de todo el sistema: ISO 8601 UTC con milisegundos y sufijo Z,
    # para poder ordenar eventos de varios contenedores sin ambigüedad de zona.
    formatter = logging.Formatter(
        fmt="%(asctime)s.%(msecs)03dZ | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    formatter.converter = time.gmtime
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(nivel)