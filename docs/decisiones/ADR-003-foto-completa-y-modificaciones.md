# ADR-003: Foto completa semanal, con adiciones y modificaciones por lotes de `id_contrato`

- **Estado:** Aceptada
- **Fecha:** 2026-12-21
- **Fase:** F1

## Contexto

Hay que decidir dos cosas:

1. **¿Foto completa o carga incremental?**
   - Una foto completa vuelve a bajar todo el alcance cada semana.
   - Una carga incremental baja solo lo que cambió desde la vez anterior.
2. **¿Cómo se bajan adiciones y modificaciones?** Esos dos datasets no tienen columna de departamento: solo se pueden filtrar por `id_contrato`.

Hechos medidos en la F1, el 21-dic-2026 y sin token (detalle en el [perfilamiento](../perfilamiento.md)):

- **Contratos y procesos se recrean cada día.** Las 31.793 filas de los contratos del Atlántico de 2025 tienen el mismo `:created_at` y el mismo `:updated_at` (2026-12-21 08:41 UTC). Las 50.249 de procesos, también. Los campos de sistema de Socrata no distinguen lo que cambió.
- **`ultima_actualizacion` no sirve como marca de cambio.**
  - Sí sigue a las modificaciones: coincide al minuto con la última aprobación en 13.650 de 14.309 contratos.
  - Pero es nula en el 54 % de los contratos y no se mueve con los pagos. De los 17.214 contratos sin esa fecha, 13.265 ya tienen facturas y 6.540 tienen pagos, y lo facturado y lo pagado son justo lo que usa I11.
- **Modificaciones llega con más de un mes de retraso.**
  - En todo el país, el 93,5 % de las adiciones de noviembre de 2026 y el 98,9 % de las de diciembre todavía no tienen detalle en modificaciones. Hasta agosto, solo el 1–1,5 % no lo tiene.
  - La última carga de modificaciones es del 10-dic-2026, mientras que adiciones llega hasta el 18-dic.
- **Tamaño.**
  - El Atlántico tiene 193.681 contratos y el Caribe, 702.678. Esos totales incluyen los contratos sin `fecha_de_firma`: 2.133 en el Atlántico y 7.269 en el Caribe. Los demás se firmaron entre 2016 y 2026.
  - El país tiene 8.726.608 adiciones y 8.422.500 modificaciones, según la descarga masiva. La ficha del portal dice 11,4 millones de modificaciones, pero esa cifra está desactualizada.
  - Un `count(*)` nacional no responde en 90 s.

## Opciones consideradas

| | Método | Cómo | Medición |
|---|---|---|---|
| A | Lotes de `id_contrato` | `/resource/<id>.csv?$select=<lista blanca>&$where=id_contrato in (…300 IDs…)` | Para los 31.793 contratos de la muestra: 106 lotes por tabla, 194 s en adiciones y 193 s en modificaciones. Son 6,1 s por cada 1.000 contratos y por tabla. Con un `count(*)` por lote para conciliarlo, se midió otra vez: 212 peticiones por tabla, 164 s y 191 s. El conteo casi no suma tiempo |
| B | Descarga masiva con `$select` | `/resource/<id>.csv?$select=<lista blanca>&$limit=100000000`, y después se cruza con los contratos en DuckDB | Para todo el país, con las columnas de la F1 (que incluían texto libre): adiciones, 680 MB comprimidos en 12 min 50 s; modificaciones, 1,8 GB en 41 min. Con la lista blanca definitiva: adiciones, 183 MB en 3 min 4 s; modificaciones, unos 12 min (estimado, porque el tiempo baja en proporción a los bytes). Cruzar en DuckDB tarda menos de 1,5 min por tabla |
| C | Exportación del portal | `/api/v3/views/<id>/export.csv` | Se midió 60 s por tabla hacia `/dev/null`, sin guardar nada: 59 MB de adiciones y 45 MB de modificaciones (comprimidos), la misma velocidad que B. Como no admite `$select`, esos bytes traían columnas fuera de la lista blanca |
| D | Descarga clásica | `rows.csv?accessType=DOWNLOAD` | Responde 410: está deprecada |

En la muestra, A y B traen exactamente las mismas filas: 26.443 adiciones y 24.993 modificaciones, sin faltantes, sobrantes ni repetidos.

1. **A, por lotes.**
   - A favor:
     - cada petición es pequeña y, si falla, se puede repetir por separado (los reintentos automáticos llegan en la F3);
     - baja solo lo del alcance;
     - es el mismo mecanismo que ya bajan procesos y proveedores, construido y probado en `radar.extract`.
   - En contra: el tiempo crece con el alcance. Para adiciones y modificaciones, el Atlántico tarda unos 40 minutos y el Caribe unas 2,4 horas, sin token y en serie.
2. **B, masiva.**
   - A favor: es la más rápida. Tarda unos 15 minutos para todo el país, con un departamento o con ocho.
   - En contra:
     - cada tabla es un solo flujo largo que no se puede reanudar. El primer intento se colgó sin dar error (el computador entró en reposo) y hubo que repetirlo entero;
     - el `count(*)` nacional no responde, así que no hay contra qué conciliar la descarga;
     - baja 17 millones de filas de todo el país, y el Atlántico usa unas 300.000 (el 2 %, estimado a partir de la muestra).
3. **C, exportación.**
   - Trae todas las columnas, incluido texto libre que puede tener datos personales.
   - Rompe la regla de la lista blanca, así que se descarta y la medición no se repite.
4. **D.** Ya no funciona.

## Decisión

Foto completa cada semana:

- **Contratos:** por departamento y año, en páginas de 50.000, más una partición para los que no tienen `fecha_de_firma`. La suma de las particiones se concilia con el `count(*)` del departamento.
- **Lo que cuelga de los contratos:** en lotes de 300 IDs de esos contratos (método A):
  - procesos, por portafolio;
  - adiciones y modificaciones, por `id_contrato`;
  - proveedores, por código.

Para el alcance del MVP, que es el Atlántico, la diferencia de tiempo entre A y B no pesa en una carga semanal: son unos 40 minutos contra unos 15. Pesan más tres ventajas de A:

- un corte cuesta un lote y no la tabla entera;
- cada respuesta se puede verificar;
- hay un solo mecanismo para todo lo que cuelga del contrato.

## Consecuencias

- **Tiempo estimado**, sin token: lo que tardó la muestra con el conteo de cada lote (8 min 59 s), en proporción al número de contratos.
  - Atlántico: unos 55 minutos la foto entera.
  - Caribe: unas 3,3 horas. Cabe en el límite de 6 horas de GitHub Actions, pero es lento.
- **Robustez.** Cada lote y cada partición se concilian con su `count(*)`. Los reintentos con espera llegan en la F3, y funcionan igual para todos los lotes.
- **Cambios de la semana.** No hace falta una marca de cambio. Las novedades salen de comparar dos fotos completas, como ya dice el diseño técnico §7.
- **Lo que se baja de más y lo que no se baja.**
  - Se bajan todos los procesos de los portafolios de los contratos, aunque no sean el proceso del contrato: en la muestra, 627 de 20.758 (619 en «Evaluación» y 8 cancelados). Por eso el contrato se une al proceso de su aviso ([perfilamiento](../perfilamiento.md) §4).
  - Quedan fuera los portafolios sin contrato. Si un indicador los necesitara, se agregaría la consulta por `departamento_entidad`.
- **El retraso de modificaciones.** Cada foto trae solo lo que la fuente ya publicó. El reporte de calidad cuenta las adiciones que todavía no tienen detalle.
- **Deuda:** pedir los lotes en paralelo y medir otra vez con token, que la API atiende con más cuota.

## Seguimiento (F3)

La primera foto completa del Atlántico se bajó el 22-dic-2026, con token y los lotes en serie:

| Tabla | Filas | Partes | Consultas | Tiempo | Parquet |
|---|---|---|---|---|---|
| Contratos | 193.681 | 13 particiones | 27 | 1 min 32 s | 18,9 MB |
| Procesos | 126.088 | 407 lotes | 814 | 3 min 33 s | 7,8 MB |
| Adiciones | 164.319 | 646 lotes | 1.292 | 10 min 28 s | 3,8 MB |
| Modificaciones | 158.422 | 646 lotes | 1.292 | 20 min 55 s | 10,8 MB |
| Proveedores | 50.351 | 173 lotes | 346 | 1 min 27 s | 0,7 MB |
| **Total** | **692.861** | | **3.771** | **38 min** | **42 MB** |

Al total se suman 5 consultas del contrato de esquema. No hizo falta ningún reintento.

- **La decisión no cambia.** La foto entera tardó 38 minutos, contra los 55 estimados. No fue por el token, que casi no acelera cada consulta (0,43 s de mediana contra 0,48 s sin él): lo que da es más cuota. La API respondió más rápido que en la F1 (0,60 s por consulta contra 0,77), y no se midió por qué.
- **Ya están** los reintentos con espera y la partición de los contratos sin fecha de firma. Cada lote y cada partición se concilian con su `count(*)`.
- **La fuente puede actualizarse a mitad de una foto.** Entonces la extracción falla, no publica nada y se vuelve a correr. Las últimas actualizaciones fueron de madrugada, hora de Colombia: proveedores a las 00:47, adiciones a la 01:08, procesos a las 03:37 y contratos a las 03:41. Conviene correrla de día.
- **Caribe:** en proporción al número de contratos (3,6 veces los del Atlántico), unas 2,3 horas en serie. Sigue pasando de una hora, así que los lotes en paralelo se evalúan en la F10.

## Cuándo se reconsideraría

- **Con el Caribe (F10).** A tardaría unas 2,4 horas en adiciones y modificaciones, y B unos 15 minutos. Si con token y lotes en paralelo la foto del Caribe sigue pasando de una hora, esas dos tablas se cambian a B. Para que eso funcione, hay que cortar la descarga cuando se estanque y repetir la tabla entera.
- **Si la fuente publica una marca de cambio confiable.** Por ejemplo, un `:updated_at` que cambie por fila o una fecha de carga de cada registro. Entonces se evaluaría una carga incremental. `fecha_de_carga` de modificaciones es una candidata, pero antes hay que verificar su zona horaria y qué marca.
