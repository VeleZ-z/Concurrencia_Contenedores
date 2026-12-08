# Comparativa segura H8 frente a ingenua H9

**La corrida ingenua es solo demostración; no es la corrida de entrega.**

Ambas corridas usaron `SEED_ROWS=600`. Los valores seguros se leyeron de `evidence/safe/h08/verify-final.txt` y `resultados.log`; los ingenuos se calcularon de `resumen-bd.txt` y del archivo compartido de esta corrida.

| Métrica | Segura H8 | Ingenua H9 |
|---|---:|---:|
| Filas de input | 600 | 600 |
| Filas de result | 600 | 1803 |
| input_id repetidos | 0 | 540 |
| Líneas del archivo | 600 | 1803 |
| Líneas válidas | 600 | 1497 |
| Líneas mal formadas | 0 | 306 |
| Contenedores con resultados | 6 | 6 |

La versión ingenua muestra duplicados porque varios workers pueden leer el mismo lote antes de que otro lo actualice. El archivo se corrompe porque cada línea se escribe en fragmentos sin mutex ni `flock`.

No se compara velocidad: los retardos y el objetivo de ambas corridas son distintos.
