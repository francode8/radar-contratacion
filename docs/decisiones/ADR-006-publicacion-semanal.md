# ADR-006: La actualización semanal corre en GitHub Actions y publica todo o nada

- **Estado:** Aceptada
- **Fecha:** 2026-12-23
- **Fase:** F6

## Contexto

Hasta la F5, actualizar los datos era correr `make pipeline` en el Mac y subir ocho archivos a mano. Había que decidir dónde corre solo, cómo se publica y qué lo impide.

Los hechos que condicionan la decisión:

- **Los registros son públicos.** En un repositorio público, cualquiera con cuenta de GitHub ve los registros, los resúmenes y los artefactos. Y un error de dbt puede traer el dato que no pudo convertir: en una prueba salió el nombre, inventado, de una persona.
- **El horario no es exacto.** GitHub puede atrasar una corrida programada, o perderla. Una que falla avisa por correo; una que nunca empieza, no.
- **Una foto puede pasar todas las pruebas de dbt y estar mal.** Con otra sal, ninguna clave de proveedor cruza con las publicadas. Con la fuente a medias, faltan contratos. Solo se nota al comparar con la foto anterior.
- **Una cesión cambia el proveedor de un contrato.** Entre 2015 y 2026 nunca tocaron más de 28 contratos en una semana, el 0,014 %. Con otra sal cambia el 100 %.
- **Un horario se apaga** tras 60 días sin actividad en el repositorio. La documentación no define qué es actividad.

## Opciones consideradas

**Dónde corre**

1. **El Mac, con una tarea programada.** No hay que llevar la sal a otro lugar. Pero depende de que esté encendido, y nadie más puede ver qué corrió.
2. **GitHub Actions.** Es gratis en un repositorio público, corre el código de `main` y deja el registro a la vista. A cambio, la hora no es exacta, y la sal vive en un lugar más.
3. **Un servidor propio o un orquestador, como Airflow.** Es puntual y sabe reintentar, pero cuesta y hay que administrarlo. Es demasiado para una corrida por semana.

**Cómo se publica**

1. **Reemplazar los archivos del último release, uno por uno.** Mientras dura, hay archivos de dos semanas distintas. Si se corta, quedan así.
2. **Un release nuevo, preparado como borrador.** Nadie lo ve hasta que está completo, y los anteriores quedan de historia.

**Cuántas claves de proveedor pueden cambiar**

1. **Ninguna,** como pedía el plan de trabajo. Detendría corridas buenas, por las cesiones.
2. **Hasta el 1 %.** Son unos 1.900 contratos, casi tantos como todas las cesiones publicadas desde que hay datos (2.174).

**Cómo evitar que GitHub apague el horario**

1. **Una acción de *keepalive*,** que hace un commit cada tanto. Necesita permiso de escribir, y a la más conocida GitHub la bloqueó por incumplir sus términos.
2. **Nada especial.** Publicar un release cada semana parece contar como actividad: un repositorio con release diario siguió activo casi 15 meses sin un solo commit.

## Decisión

**GitHub Actions, cada lunes a las 06:17 de Bogotá, con dos respaldos: el lunes a las 12:17 y el martes a las 06:17.** Los respaldos solo trabajan si esa semana todavía no tiene datos. Hacen de reintento: cubren un horario perdido, la fuente caída o una fuente que cambió a mitad de la foto.

**El del martes está porque GitHub no promete la hora.** En diciembre de 2026 hay reportes de atrasos de 8 a 17 horas y de corridas perdidas ([215049](https://github.com/orgs/community/discussions/215049), [214219](https://github.com/orgs/community/discussions/214219)), sin confirmación de GitHub. Con 14 horas de atraso, el de las 12:17 caería cuando la fuente se está actualizando.

**Tres jobs, cada uno con lo justo:**

| Job | Qué hace | Permiso | Secretos |
|---|---|---|---|
| `decidir` | Mira si esta semana ya tiene datos | Leer | Ninguno |
| `construir` | Baja la foto, corre dbt, exporta y compara | Leer | El token y la sal, solo en los pasos que los usan |
| `publicar` | Compara otra vez y publica | Escribir | Ninguno |

**Todo o nada.** Los ocho Parquet se suben a un borrador, se compara el SHA-256 de cada uno y un solo cambio lo hace visible. Si algo falla antes, `latest` no cambia, y la corrida siguiente borra el borrador.

**No se publica nada si:**

- falla una prueba de dbt que detiene, o la guarda de datos personales de `make export`;
- más del 1 % de los contratos que ya estaban cambió de clave de proveedor;
- más del 1 % de los contratos, o de las modificaciones, desapareció;
- la foto no es más nueva que la publicada, o falta uno de los ocho archivos;
- ya existe la etiqueta de ese día, de un release borrado o sin terminar.

**Avisa, y no lo corrige.** Si los datos de la semana ya salieron, pero `latest` lleva a otro release, la corrida falla y dice con qué comando se arregla. No lo cambia sola: alguien pudo hacerlo a propósito, para devolver esa publicación.

**Dos clases de etiqueta.** `datos-AAAA-MM-DD` para los datos, siempre *latest*, que es lo que lee el tablero. `vX.Y.Z` para el código, desde la v0.4.0 sin archivos y nunca *latest*.

**Los registros llevan solo conteos.** dbt corre con `DBT_LOG_LEVEL=none`, y qué falló lo dice `make resumen`. De un error de DuckDB solo sale su clase. Entre jobs solo pasan los ocho Parquet que se van a publicar.

**Cada paso tiene su límite de tiempo,** menor que el de su job. Si se le acaba a un job, GitHub da la corrida por cancelada y no hay resumen. Si se le acaba a un paso, la corrida falla y avisa. Lo medí con dos corridas de prueba.

**Sin *keepalive*.** El release semanal es la actividad.

La lógica está en Python, con pruebas ([`radar.publicacion`](../../src/radar/publicacion/)). El [flujo](../../.github/workflows/actualizacion_semanal.yml) solo la llama. Qué mirar y qué hacer cuando algo falla: [`docs/operacion.md`](../operacion.md).

## Consecuencias

- **Cualquiera puede ver qué corrió.** El release dice con qué commit se hizo.
- **Una corrida que nunca empieza no avisa.** Por eso la fecha de los datos está a la vista en el README, y la guía dice qué mirar el lunes por la tarde.
- **La sal vive en un tercer lugar,** los secretos de GitHub ([ADR-005](ADR-005-seudonimos-para-las-personas.md)). El flujo que la usa no corre en los PR.
- **`publicar` puede más de lo que necesita.** GitHub no tiene un permiso solo para releases: `contents: write` también deja crear ramas y etiquetas. `main` sigue protegida.
- **Los ocho Parquet quedan un día como artefacto,** y se pueden bajar aunque después no se publiquen. Ya pasaron la guarda de datos personales.
- **Lo que alguien ya descargó no se puede recuperar.** Devolver una publicación quita el release, no las copias.
- **Cada semana suma unos 19 MB.** GitHub no limita el total de los releases.
- **Riesgo que queda:** que un release cuente como actividad es una observación, no una regla escrita. Hay que comprobarlo cuando el repositorio lleve 60 días sin commits.

## Cuándo se reconsideraría

- Si GitHub pierde lunes seguido: se puede lanzar la misma corrida desde otro lado, sin cambiar lo demás. A mano empieza en segundos.
- Si el tope del 1 % detiene corridas buenas.
- Si con el Caribe completo (F10) la foto se acerca a las seis horas que puede durar un job.
