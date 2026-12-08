# Evidencias

Las evidencias se generan con ejecuciones reales y se guardan sin editar sus resultados.

- `safe/`: corridas del modo seguro, salidas SQL y copias del archivo compartido.
- `naive/`: corridas de comparación del modo ingenuo. Puede estar vacía hasta H9.
- `screenshots/`: capturas de la ejecución y de los contenedores. Puede estar vacía hasta H8.

Las carpetas vacías no necesitan archivos marcadores. Cualquier comando o script que escriba en ellas debe crear primero la ruta con `mkdir -p`.
