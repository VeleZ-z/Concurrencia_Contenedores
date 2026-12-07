from __future__ import annotations

import hashlib
import random
import time


def procesar(description: str, retardo_min_ms: int, retardo_max_ms: int) -> str:
    """Calcula el hash y simula trabajo; no abre transacciones ni archivos."""
    digest = hashlib.sha256(description.encode("utf-8")).hexdigest()
    retardo_ms = random.uniform(retardo_min_ms, retardo_max_ms)
    time.sleep(retardo_ms / 1000.0)
    return digest