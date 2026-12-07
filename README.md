# Concurrencia con contenedores

Laboratorio de Sistemas Operativos para procesar registros de forma concurrente con PostgreSQL, Podman y varios workers. El resultado debe mostrar cómo se evitan duplicados, condiciones de carrera y escrituras corruptas.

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

## Estado actual

Este commit crea la estructura del repositorio. Los scripts de ejecución, la aplicación y las verificaciones se implementan en etapas posteriores.

Cuando estén disponibles, los comandos previstos son:

```bash
./scripts/up.sh
./scripts/verify.sh
./scripts/down.sh
```

## Estructura

| Ruta | Contenido |
|---|---|
| `app/` | Imagen y código de inicialización y workers. |
| `sql/` | Esquema, datos iniciales y consultas de verificación. |
| `scripts/` | Ejecución, reset y recolección de evidencias. |
| `evidence/` | Salidas de las corridas segura e ingenua y capturas. |
| `docs/` | Enunciado, arquitectura, decisiones, informe y sustentación. |

## Estilo de trabajo

El código y los comentarios deben ser fáciles de explicar por cualquier integrante. Las evidencias se obtienen de ejecuciones reales; no se editan para aparentar concurrencia ni resultados correctos.
