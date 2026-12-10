# Decisiones de diseño

| # | Decisión | Justificación |
|---|---|---|
| D1 | Python 3.12 y `psycopg2-binary` con versión fija. | Sintaxis breve y locks disponibles en la biblioteca estándar. |
| D2 | PostgreSQL 16 Alpine. | Soporta transacciones, locks de fila y `SKIP LOCKED`. |
| D3 | `docker-compose.yml` ejecutado con `podman compose`. | La instalación disponible ya funciona contra el socket rootless. |
| D4 | Servicios `db`, `init` y seis workers explícitos. | Supera el mínimo de cinco y facilita nombres y evidencias. |
| D5 | Una sola imagen para `init` y workers. | Reduce archivos y diferencias de entorno. |
| D6 | Imágenes externas con nombres completos y tags fijos. | Evita la resolución ambigua de nombres cortos en Podman. |
| D7 | Esquema exacto del enunciado. | Mantiene la correspondencia con la rúbrica y permite la demo ingenua. |
| D8 | Tx1 reclama hasta `BATCH_SIZE=3` filas y las marca `in_process` con un solo `UPDATE`; Tx2 se ejecuta por fila. | Los locks duran poco y cada resultado queda atómicamente asociado a su cambio a `processed`. |
| D9 | Procesar equivale a calcular SHA-256 y simular trabajo con una pausa configurable. | Produce un resultado verificable y una ventana de concurrencia observable. |
| D10 | Dos hilos por worker, cada uno con su propia conexión. | Permite demostrar concurrencia dentro y entre contenedores sin compartir conexiones. |
| D11 | Locks de fila, `threading.Lock` y `fcntl.flock`. | La BD evita reclamos duplicados; el mutex excluye hilos que comparten descriptor; `flock` coordina contenedores. |
| D12 | Un `os.open` por proceso, un único `os.write` por línea y `fsync` dentro de la sección crítica. | Evita fragmentación entre hilos y contenedores sin mantener el lock durante el procesamiento. |
| D13 | Identificador `worker-N/tM`. | Distingue contenedor e hilo y cabe en la columna del enunciado. |
| D14 | Salida correcta después de dos consultas vacías consecutivas. | Permite terminar cuando no queda trabajo pendiente. |
| D15 | Reintentos de conexión con backoff registrado. | Las dependencias de arranque no sustituyen la tolerancia a errores de conexión. |
| D16 | Modo ingenuo aislado en archivos y ejecución separados. | Demuestra los defectos sin convertirlos en la configuración predeterminada. |
| D17 | No publicar el puerto 5432. | Evita conflictos y exposición innecesaria en el host. |
| D18 | Logs de aplicación en UTC con milisegundos. | Facilita ordenar y comparar eventos de varios contenedores. |
| D19 | Commits `v1.<hito>.<parche> - Descripción`, ramas desde el segundo hito, merge a `main` con la última versión del hito, tag anotado y push manual del usuario a `main`. | Conserva historial comprensible sin force push ni publicaciones automáticas. |
| D20 | El arranque, la parada, el reset y el modo ingenuo se documentan como comandos de Compose; los scripts se limitan a verificación y recolección de evidencias. | Evita duplicar comandos y hace visible cada operación, especialmente el borrado confirmado de volúmenes. |
| D21 | `init` usa root únicamente para `chown`; después Python ejecuta `setgroups([])`, `setgid(1000)` y `setuid(1000)` antes de importar el inicializador. | Reduce el proceso con privilegios a una sola operación y deja un log de identidad comprobable. |

## Riesgos aceptados

- Si un worker muere después de reclamar un lote, esas filas pueden quedar `in_process`. Se documentará la prueba y no se recuperarán manualmente durante la demostración.
- `SERIAL` garantiza unicidad, no contigüidad. Los huecos son válidos.
- `CURRENT_TIMESTAMP` representa el inicio de la transacción; los logs de aplicación usan el reloj del worker.
