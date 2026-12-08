# Concurrencia con contenedores

Laboratorio de Sistemas Operativos para procesar registros de forma concurrente con PostgreSQL, Podman y seis workers. El resultado permite comprobar cómo se evitan duplicados, condiciones de carrera y escrituras corruptas.

## Requisitos

- Linux con servicios de usuario de `systemd`.
- Podman rootless y `podman compose`.
- Git.
- No hace falta instalar `psql` en el host: se usa el cliente incluido en la imagen de PostgreSQL.

## Preparación

Activa el socket de usuario:

```bash
systemctl --user enable --now podman.socket
```

Copia el archivo de variables y cambia la contraseña local:

```bash
cp .env.example .env
```

`.env` no se versiona. No compartas su contenido.

## Ejecución segura

Desde la raíz del repositorio:

```bash
podman compose -p concurrencia up -d --build
./scripts/verify.sh
podman compose -p concurrencia ps -a
```

Compose levanta PostgreSQL, espera su healthcheck, ejecuta el inicializador y después arranca seis workers. La verificación espera a que terminen, ejecuta `sql/99_verify.sql` y compara la base con `resultados.log`.

Para revisar los servicios definidos sin mostrar variables sensibles:

```bash
podman compose -p concurrencia config --services
```

## Parada y limpieza

Detener y retirar los contenedores y la red, conservando los volúmenes:

```bash
podman compose -p concurrencia down
```

El reset es destructivo. Solo se ejecuta después de confirmar explícitamente que se pueden borrar los datos:

```bash
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data
```

## Modo ingenuo

La comparación ingenua se habilita en H9 y nunca sustituye la corrida segura final. Se ejecutará mediante Compose, sin un script aparte:

```bash
export WORKER_MODE=naive
podman compose -p concurrencia up -d --build
./scripts/verify.sh
```

Antes de esa prueba hay que partir de una base limpia mediante el reset confirmado. Después se vuelve a `WORKER_MODE=safe`.

## Evidencias

La recolección ampliada de logs, métricas y capturas corresponde a H8:

```bash
./scripts/collect_evidence.sh
```

Las carpetas de evidencias vacías se crean con `mkdir -p` cuando un comando vaya a escribir en ellas.

## Estructura

| Ruta | Contenido |
|---|---|
| `app/` | Imagen y código de inicialización y workers. |
| `sql/` | Esquema, datos iniciales y consultas de verificación. |
| `scripts/` | Verificación y recolección de evidencias. |
| `evidence/` | Salidas de corridas seguras e ingenuas y capturas. |
| `docs/` | Enunciado, arquitectura, decisiones, informe y sustentación. |

## Estilo de trabajo

El código y los comentarios deben ser fáciles de explicar por cualquier integrante. Las evidencias se obtienen de ejecuciones reales; no se editan para aparentar concurrencia ni resultados correctos.
