# Arquitectura

El sistema tiene una base PostgreSQL, un inicializador y seis workers. Todos usan la misma red interna de Compose. La base no publica puertos al host y el directorio compartido vive en un volumen independiente.

```mermaid
flowchart LR
    DB[(db<br/>PostgreSQL 16)]
    INIT[init<br/>semilla y permisos]
    PG[(pgdata)]
    SHARED[(shared_data)]

    subgraph WORKERS[Seis workers]
        W1[worker-1]
        W2[worker-2]
        W3[worker-3]
        W4[worker-4]
        W5[worker-5]
        W6[worker-6]
    end

    PG --- DB
    DB -->|healthy| INIT
    SHARED --- INIT
    INIT -->|terminó correctamente| W1
    INIT -->|terminó correctamente| W2
    INIT -->|terminó correctamente| W3
    INIT -->|terminó correctamente| W4
    INIT -->|terminó correctamente| W5
    INIT -->|terminó correctamente| W6
    W1 <-->|Tx1 y Tx2| DB
    W2 <-->|Tx1 y Tx2| DB
    W3 <-->|Tx1 y Tx2| DB
    W4 <-->|Tx1 y Tx2| DB
    W5 <-->|Tx1 y Tx2| DB
    W6 <-->|Tx1 y Tx2| DB
    W1 --> SHARED
    W2 --> SHARED
    W3 --> SHARED
    W4 --> SHARED
    W5 --> SHARED
    W6 --> SHARED
```

El inicializador crea las tablas, carga las entradas y deja `/shared` con propietario `1000:1000`. También es el único servicio que construye la imagen (`build`); los workers usan esa imagen local con `pull_policy: never` y no vuelven a construirla ni a descargarla. Es el único servicio de la aplicación que Compose configura explícitamente como root; la única operación privilegiada es el `chown`, y la caída de privilegios ocurre antes de importar `src.init_db`. El mismo comando Python vacía los grupos suplementarios y cambia a GID/UID 1000 antes de importar el módulo; el log `init_identity` permite comprobarlo. Los workers usan el usuario `1000:1000` de la imagen y esperan a que el inicializador termine correctamente.

## Trabajo por lotes

Cada worker tiene dos hilos y cada hilo abre su propia conexión. El reclamo y la escritura se separan en dos transacciones:

1. **Tx1:** selecciona hasta `BATCH_SIZE` filas `pending`, ordenadas por `id`, con `FOR UPDATE SKIP LOCKED`. Un solo `UPDATE` marca todo el lote como `in_process` y se confirma antes de procesar.
2. **Fuera de transacción:** cada hilo calcula el SHA-256 y simula el trabajo configurado.
3. **Tx2:** por cada fila inserta el resultado y cambia su estado a `processed` en el mismo commit. Después de ese commit escribe una línea en el archivo compartido.

El commit de Tx1 libera los locks, pero las filas reclamadas quedan `in_process`; `SKIP LOCKED` permite que los demás hilos continúen con otras filas `pending`.

## Tres niveles de lock

1. **Locks de fila en PostgreSQL:** impiden que dos workers reclamen el mismo lote.
2. **`threading.Lock`:** serializa los hilos de un mismo proceso. Es necesario porque comparten el descriptor y, por tanto, la misma *open file description*; `flock` por sí solo no los separa.
3. **`flock`:** coordina procesos de distintos contenedores que escriben en el mismo volumen.

La sección crítica del archivo contiene únicamente el lock, un `os.write` de la línea completa, `fsync` y la liberación. El procesamiento queda fuera para no frenar al resto.
