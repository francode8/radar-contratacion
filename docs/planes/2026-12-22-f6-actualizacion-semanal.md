# F6 · Actualización semanal — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** que cada lunes aparezca, sin que nadie toque nada, un release con datos frescos. Si algo falla, no se publica nada, los datos anteriores siguen ahí y te llega un correo.

**Arquitectura:** un flujo de GitHub Actions con tres jobs:
1. **`decidir`** mira si esta semana ya hay datos.
2. **`construir`** corre los mismos pasos de `make pipeline` y compara el resultado con el release anterior.
3. **`publicar`** sube los ocho Parquet a un borrador y lo hace visible de una sola vez.

Comparar, impedir, publicar y resumir es Python con pruebas. El YAML solo los llama.

**Stack:** el de la F5, sin dependencias nuevas: `httpx` también habla con la API de GitHub. Se agregan cuatro acciones oficiales: `upload-artifact`, `download-artifact`, `upload-pages-artifact` y `deploy-pages`.

**Spec:** [plan de trabajo §5 F6](../plan_de_trabajo.md#f6--actualización-semanal-semanas-56--v040) y [diseño técnico](../diseno_tecnico.md) (§7 novedades, §10 pruebas, §11 privacidad, §12 automatización).

## Lo que autorizas al aprobar

### Qué se publica solo, cada lunes

**Un release `datos-AAAA-MM-DD`**, marcado como *latest*, hacia las 06:17 de Bogotá (GitHub puede atrasarlo). Trae:
- **los ocho Parquet de siempre** (19 MB), con las mismas columnas y tipos de la v0.3.0. Las personas llevan seudónimo, y `make export` revisa cada celda antes;
- **las novedades desde la foto anterior:** contratos nuevos, modificaciones nuevas, cambios de estado y contratos que ya no están en la fuente. Solo conteos y valores totales.

Lo firma `github-actions[bot]`. Los releases anteriores no se tocan. **Lo que alguien ya descargó no se puede recuperar.**

**Además, en cada corrida quedan a la vista:**
- **los ocho Parquet, como artefacto, durante un día.** Así pasan de `construir` a `publicar`. Quien tenga cuenta de GitHub puede bajarlos, aunque la publicación se cancele o falle después;
- **el registro y el resumen,** desde que se escriben. Llevan solo conteos.

### Con qué permisos

| Job | Permiso en GitHub | Secretos |
|---|---|---|
| `decidir` | Leer el código | Ninguno |
| `construir` | Leer el código | El token, solo al bajar la foto. La sal, solo en los tres pasos que la usan |
| `publicar` | `contents: write` | Ninguno de los tuyos |
| Página de dbt (`docs.yml`) | `pages: write` e `id-token: write`, solo al desplegar | Ninguno |

GitHub no tiene un permiso solo para releases: `contents: write` también deja crear ramas y etiquetas. `main` sigue protegida y nada entra sin PR. El flujo con secretos no corre en los PR.

### Qué lo detiene solo

No se publica nada si:
- falla una prueba de dbt de las que detienen, o la guarda de datos personales de `make export`;
- más del 1 % de los contratos que ya estaban cambió de clave de proveedor: es otra sal;
- más del 1 % de los contratos o de las modificaciones desapareció: la fuente está incompleta;
- la foto no es más nueva que la publicada, o falta uno de los ocho archivos.

### Cómo lo detienes tú

- **Pausarlo:** en GitHub, *Actions → Actualización semanal → ··· → Disable workflow*.
- **Cortar una corrida:** *Cancel workflow*. Hasta el último paso, ni los releases ni *latest* cambian.
- **Devolver una publicación,** en este orden:
  1. pausarlo. Si no, el respaldo del mismo lunes no ve datos de la semana y publica otra vez lo mismo;
  2. `gh release edit <anterior> --latest`;
  3. `gh release delete datos-AAAA-MM-DD --cleanup-tag`;
  4. corregir el problema y activarlo de nuevo.

### Qué más subo o publico, una sola vez

1. **El canario** (Task 0): un PR a `main` con un archivo corto, sin permisos ni secretos. Corre unos segundos cada hora, hasta que lo reemplace la versión de verdad, y **falla a propósito la primera vez** para ver si te llega el correo. Va antes de las revisiones porque GitHub solo dispara horarios desde `main`. Es lo único que se fusiona sin la revisión de Codex.
2. **La rama de la F6,** antes de las revisiones, para ensayar con tus secretos en los servidores de GitHub. Los ensayos llegan como máximo a un borrador, que solo ves tú, y dejan el mismo artefacto de un día. **El PR no se abre hasta que terminen las dos revisiones.**
3. **La primera publicación,** lanzada a mano después de fusionar y antes del lunes. Así el lunes no estrena nada.
4. **La v0.4.0,** solo código y nunca *latest*, después del segundo lunes.

### Qué necesito de ti

1. Aprobar este plan.
2. Encender GitHub Pages antes de fusionar: *Settings → Pages → Source: GitHub Actions*. Es un cambio de configuración del repositorio.
3. Decirme si te llega el correo del canario. Es un fallo a propósito, y prueba el aviso que importa: el de una corrida programada.
4. Responder las preguntas de la Task 10 antes de fusionar.

## Fechas

| Cuándo | Qué queda |
|---|---|
| Antes del lunes 28-dic, 06:17 | Todo fusionado, los ensayos hechos, la página de dbt en línea y la primera publicación a mano |
| Lunes 28-dic | Primera corrida automática |
| Lunes 4-ene | Segunda corrida automática. Después, un PR de cierre con la evidencia y la **v0.4.0** |

Si el domingo 27 en la noche no está listo y probado, todo se corre una semana: 4 y 11 de enero.

## Hechos confirmados al planear

**GitHub**
- `schedule` y `workflow_dispatch` solo funcionan si el archivo ya está en `main`. Una vez ahí, una corrida a mano puede usar la versión de otra rama: así se ensaya el archivo exacto que se va a fusionar ([documentación](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)).
- Un horario puede atrasarse, y en horas de mucha carga, como el inicio de cada hora, algunas corridas se pierden.
- **Riesgo nuevo:** hay reportes recientes de repositorios nuevos donde el horario nunca se dispara, aunque a mano sí funcione ([1](https://github.com/orgs/community/discussions/215653), [2](https://github.com/orgs/community/discussions/215257)), y otro donde llega con 8 a 14 horas de atraso y se pierde un día ([3](https://github.com/orgs/community/discussions/201738)). El nuestro es del 21 de diciembre.
- **Una corrida que falla avisa; una que nunca empieza, no.** Por eso la fecha de los últimos datos va a la vista en el README.
- Si varios releases salen del mismo commit, hay que decir cuál es *latest*. Un borrador o un pre-release nunca lo es.
- **La regla de los 60 días:** la documentación no define «actividad», pero hay evidencia de que publicar un release cuenta. Un repositorio con release diario siguió activo casi 15 meses sin un solo commit; cuando dejó de publicar, GitHub lo apagó justo a los 60 días ([daoudeddy/xmltv-epg](https://github.com/daoudeddy/xmltv-epg)). Una acción de *keepalive* muy conocida, `gautamkrishnar/keepalive-workflow`, está bloqueada desde abril de 2025 por los términos de GitHub. Otros tres repositorios que publican solos llevan entre 8 y 25 meses sin commits y siguen activos. Como no es una regla escrita, queda anotado comprobarlo cuando este lleve 60 días sin commits.
- El correo de un fallo le llega a quien cambió por última vez el horario. Será tu cuenta, porque con ella se fusiona.

**Los datos**
- Las últimas actualizaciones de la fuente fueron entre las 00:47 y las 03:41 de Bogotá. A las 06:17 ya debería haber terminado.
- La foto lleva la fecha de Bogotá, no la del servidor, que usa UTC. El extractor ya lo hace, y tiene prueba.
- La hora y los hilos del servidor no cambian los datos: la misma foto da los ocho Parquet idénticos con `TZ=UTC` y con 1 o 4 hilos. Falta verlo en Linux (Task 8).
- Las cesiones nunca han tocado más de 28 contratos en una semana: el 0,014 %. Con otra sal cambia el 100 %.
- No hay dos fotos de versiones distintas para medir cuántos contratos desaparecen en una semana. La primera medida saldrá del ensayo.

**Los registros**
- Si falla una prueba, dbt imprime su nombre y cuántas filas halló. Pero si falla una conversión, **imprime el valor**: lo probé y salió el nombre inventado de una persona. Con `DBT_LOG_LEVEL=none` no imprime nada, y qué falló queda en `run_results.json`.

**El cambio de año**
- Con la muestra inventada y un contrato firmado en 2027, el build y la exportación pasan.
- El calendario puede detener el build antes de 2028: en 2025, los contratos que terminaban después de ese año pasaron del 1 % en octubre. Hay que agregar los festivos de 2028 antes de octubre de 2027.

## Decisiones de este plan (para tu revisión)

1. **Primero lo que puede tumbar la fase:** si GitHub dispara horarios en este repositorio (Task 0) y si datos.gov.co responde desde sus servidores (Task 1).
   - Si el horario no se dispara, te lo digo antes de fusionar y lo decidimos. Lo más simple sería que tu Mac lance la corrida los lunes; lo demás no cambia.
2. **Dos horarios el mismo lunes:** 06:17 y 12:17 (`17 11 * * 1` y `17 17 * * 1` en UTC). El segundo solo trabaja si esta semana no hay datos. Cubre un horario perdido, la fuente caída y una fuente que cambió a mitad de la foto. Por eso no hay reintentos dentro de la corrida.
   - Costo: si una prueba detiene la primera, te llegan dos correos.
   - Si el canario muestra atrasos de horas o corridas perdidas, agrego un tercero el martes a las 06:17. Con 14 horas de atraso, el de las 12:17 caería cuando la fuente se está actualizando.
   - GitHub ya permite escribir la hora de Bogotá (`timezone`). Uso UTC, que es lo de siempre: Colombia no cambia de hora y da lo mismo.
3. **Dos clases de etiqueta.** `datos-AAAA-MM-DD` para los datos, siempre *latest*. `vX.Y.Z` para el código, siempre con `--latest=false`: sin archivos de datos, dejaría roto el tablero.
4. **Tope del 1 % para las claves** *(cambia el plan de trabajo, que pedía cero cambios)*. Son unos 1.900 contratos, casi tantos como todas las cesiones publicadas desde que hay datos (2.174). Exigir cero detendría corridas buenas.
5. **Todo o nada.** Los ocho archivos se suben a un borrador, se compara el SHA-256 de cada uno y un solo cambio lo hace visible. Si se corta antes, *latest* no se entera, y la corrida siguiente borra el borrador. Repetir la corrida del mismo día no cambia nada.
6. **Sin *keepalive*** *(cambia el plan de trabajo)*. El release semanal ya es la actividad, sin permisos extra. Si el flujo fallara 60 días seguidos, GitHub lo apagaría, pero antes habría enviado unos 17 correos.
7. **La página de dbt sale de la muestra inventada,** que no necesita secretos. Muestra lo mismo: modelos, columnas, SQL y linaje.
8. **`dq_resultados` no se publica todavía.** Sus conteos se ven en el resumen de cada corrida. Será la novena tabla cuando el tablero la use (F9). Corrijo `data/README.md`, que la prometía para esta fase.
9. **Tres modos a mano:** `comparar` (por defecto, sin permiso de escribir ni artefacto), `borrador` y `publicar`, que solo funciona desde `main`.
10. **Ejecución:** la hago yo en esta sesión, con TDD, porque cada tarea usa la anterior. Codex revisa toda la rama y después la sesión principal.

## Restricciones globales

- `make check` en verde antes de cada commit. Las pruebas no salen a internet.
- **Registros y resúmenes llevan solo conteos:** ni nombres, ni documentos, ni filas de ejemplo. Nunca se sube `data/raw/`, la base ni `transform/target/`, tampoco a la caché. Entre jobs solo pasan los ocho Parquet, y se borran al día siguiente.
- La sal y el token llegan solo al paso que los usa. Las acciones van fijadas por SHA. Claude no escribe secretos ni muestra su valor.
- Commits con Conventional Commits en español y el trailer `Co-Authored-By` de Claude. Nunca directo a `main`.
- Ni el correo personal ni rutas locales en ningún archivo.
- Las novedades son novedades, no alertas. Ningún registro se borra en silencio: los que desaparecen de la fuente se cuentan.
- `mart_contratos_mensual.parquet` conserva sus columnas y sus tipos.

## Foco de revisión

1. **GitHub atrasa el primer horario y los dos corren seguidos.** Solo debe salir un release → Task 3 `test_el_respaldo_no_hace_nada_si_ya_hay_datos_de_la_semana`.
2. **Alguien repite hoy un job de la semana pasada.** Su foto vieja no puede tapar la nueva → Task 3 `test_una_foto_mas_vieja_no_se_publica`.
3. **Un release de código queda como *latest* por error.** La comparación debe usar el último que sí trae datos, y publicar lo corrige → Task 3 `test_un_release_sin_datos_no_sirve_para_comparar`.
4. **GitHub publica, pero la respuesta se pierde.** Al repetir, no debe fallar ni publicar dos veces → Task 3 `test_si_se_pierde_la_respuesta_repetir_no_dana_nada`.
5. **Un error de dbt trae el nombre de una persona.** No puede llegar al registro ni al resumen → Task 4 `test_un_error_de_dbt_no_muestra_el_dato`.

---

### Task 0: El canario

**Archivos:** crear `.github/workflows/actualizacion_semanal.yml`, en la rama `ci/f6-canario`.

- [ ] **Paso 1:** el archivo completo, que la Task 5 reemplaza:

```yaml
# Canario: comprueba si GitHub dispara los horarios de este repositorio, con cuánto atraso, y si
# avisa cuando uno falla. No baja, lee ni publica nada. Lo reemplaza la actualización semanal.
name: Actualización semanal
on:
  schedule:
    - cron: "17 11 * * *" # las dos horas de la versión de verdad, pero todos los días
    - cron: "17 17 * * *"
    - cron: "47 * * * *" # y cada hora, para saberlo pronto
  workflow_dispatch:
permissions: {}
jobs:
  canario:
    name: Canario del horario
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Anotar la hora esperada y la real
        env:
          HORARIO: ${{ github.event.schedule }}
        run: echo "Horario en UTC $HORARIO · llegó a las $(date -u +%H:%M)"
      - name: Fallar a propósito la primera vez, para ver si llega el correo
        if: github.event_name == 'schedule' && github.run_number <= 2
        run: exit 1
```

- [ ] **Paso 2:** `make check`, PR con el milestone F6, CI en verde y fusión con el correo noreply.
- [ ] **Paso 3:** lanzarlo una vez a mano: GitHub lo exige para poder correrlo después desde otra rama. Es la corrida 1, y la primera programada es la 2.
- [ ] **Paso 4:** ver si se dispara solo: `gh api "repos/francode8/radar-contratacion/actions/runs?event=schedule"`. La primera debe fallar, y **(tú)** me dices si llegó el correo. Si en 12 horas no hay ninguna, aplicar la decisión 1. El aviso se configura en [Settings → Notifications → Actions](https://github.com/settings/notifications).
- [ ] **Paso 5:** antes de fusionar la F6, anotar la hora esperada y la real de los dos horarios diarios, y cuántas corridas de cada hora se perdieron. Con eso se decide el tercer horario.

### Task 1: datos.gov.co y los secretos, desde GitHub

**Archivos:** una versión provisional de `actualizacion_semanal.yml` en la rama de la F6. No se fusiona: la reemplaza la Task 5.

- [ ] **Paso 1: primero en el Mac,** porque el registro de GitHub se puede leer desde que se escribe. Correr los mismos pasos con la misma configuración, guardar toda la salida y buscar en ella los nombres y documentos de la foto, contando coincidencias. También con un fallo provocado. Deben ser cero.
- [ ] **Paso 2:** un solo job, a mano y con `contents: read`: `make sal`, y `make extract`, `make build` y `make export` con `ANIO=2025`. Al final, contar cuántos contratos tienen otra `proveedor_key` que en la v0.3.0.
  - La salida de `build` y `export` va a un archivo del servidor; al registro solo llega si pasó o falló, porque la protección de la Task 4 todavía no existe. Sin artefactos.
- [ ] **Paso 3:** subir la rama y correrlo: `gh workflow run actualizacion_semanal.yml --ref ci/f6-actualizacion-semanal`.
- [ ] **Paso 4: qué debe pasar.** Termina en menos de 30 minutos; no aparece el aviso de que falta el token ni un 403; menos del 1 % de las claves cambia, así que la sal es la misma. Si datos.gov.co rechaza a GitHub, me detengo y te aviso.

### Task 2: Novedades

**Archivos:** crear `src/radar/publicacion/{__init__,novedades}.py`, `tests/test_novedades.py`.

**Interfaces — produce:**
- `Novedades`, un `dataclass` inmutable: `desde, hasta: date`; `contratos, nuevos, comunes, desaparecidos, otra_clave, otro_estado: int`; `valor_nuevos, cambio_valor: Decimal`; `estados: tuple[tuple[str, str, int], ...]` (antes, ahora, contratos); `modificaciones_antes, modificaciones_nuevas, modificaciones_desaparecidas: int`;
- `comparar(anterior: Path, nueva: Path) -> Novedades`: lee `fct_contratos.parquet` y `fct_modificaciones.parquet` de dos carpetas;
- `impedimentos(novedades: Novedades) -> list[str]`: por qué no se puede publicar y qué hacer. Vacía si todo está bien. `TOPE_PORCENTAJE = 1`;
- `en_markdown(novedades: Novedades) -> str`.

- [ ] **Paso 1: escribir las pruebas que fallan,** sobre Parquet inventados:
  - `test_cuenta_lo_nuevo_lo_que_cambio_y_lo_que_ya_no_esta`, con cada cifra calculada a mano;
  - `test_la_misma_foto_no_trae_novedades`;
  - `test_otra_sal_impide_publicar` (todas las claves cambian) y `test_unas_cesiones_no_impiden_publicar` (29 de 10.000);
  - `test_el_tope_es_exacto`: con 10.000 contratos comunes, 100 cambios pasan y 101 no. Igual con los desaparecidos;
  - `test_pasar_de_sin_informacion_a_un_proveedor_no_es_otra_clave`: la clave `-1` no cuenta;
  - `test_el_texto_solo_trae_conteos`: ni `id_contrato` ni claves.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_novedades.py`. **Paso 3: implementar** con DuckDB.
- [ ] **Paso 4: verificar.** `make check`. **Commit** `feat(publicacion): novedades de la semana y topes para publicar`.

### Task 3: Publicar todo o nada

**Archivos:** crear `src/radar/publicacion/{github,release,__main__}.py`, `tests/github_falso.py`, `tests/test_publicacion.py`; modificar `Makefile` (`make novedades`).

**Interfaces — produce:**
- `github.Release`: `id: int, etiqueta: str, borrador: bool, previo: bool, publicado: datetime | None, archivos: Mapping[str, str]` (nombre → URL);
- `github.ClienteGitHub(repositorio: str, token: str | None, *, transporte=None, dormir=time.sleep)` con `releases()`, `crear_borrador(etiqueta, titulo, notas, commit)`, `subir(release, archivo) -> str` (el SHA-256 que calculó GitHub), `publicar(release)`, `borrar(release)` y `descargar(url, destino)`. Repite lo pasajero con `segundos_de_espera`. Ningún error lleva el token;
- `release.ARCHIVOS`, los de `EXPORTABLES`, que hoy son ocho; `release.fecha_de_la_foto(carpeta: Path) -> date`, que falla si falta un archivo o no son de la misma fecha;
- `release.anterior(releases) -> Release`: el más reciente ya publicado que trae `fct_contratos` y `fct_modificaciones`, los dos que se comparan. No exige los ocho: el día que se agregue una tabla, ningún release anterior la tendría;
- `release.hace_falta(releases, evento: str, hoy: date) -> bool`: con `schedule`, solo si no hay un `datos-*` desde el lunes;
- `release.publicar(github, carpeta: Path, *, commit: str | None, borrador: bool) -> str`: dice qué hizo;
- `python -m radar.publicacion hace-falta | revisar | publicar [--borrador]`. Las notas llevan las novedades, el commit, la licencia y la atribución.

**El orden de `publicar`:** comparar con el anterior → borrar borradores `datos-*` que quedaron → crear el borrador → subir y comprobar cada SHA-256 → hacerlo visible y *latest* → bajarlos sin sesión desde `latest` y comparar otra vez, insistiendo hasta cinco minutos, porque GitHub puede tardar en mostrar el cambio.

- [ ] **Paso 1: escribir las pruebas que fallan,** contra un GitHub falso en memoria (`httpx.MockTransport`):
  - `test_publica_los_ocho_y_quedan_como_latest`;
  - `test_si_se_corta_latest_no_cambia[...]`: un corte al crear, en cada una de las ocho subidas y al publicar; un SHA-256 distinto; y un archivo que GitHub dejó a medias;
  - `test_la_corrida_siguiente_borra_el_borrador_que_quedo`, y nunca un borrador con otra etiqueta;
  - `test_repetir_la_corrida_del_mismo_dia_no_cambia_nada`;
  - `test_una_tabla_nueva_no_impide_publicar`: el anterior trae ocho archivos y la foto nueva, nueve;
  - `test_latest_tarda_en_cambiar`: si al final cambia, la corrida pasa. Si no, el mensaje dice que el release ya está publicado y qué hacer;
  - `test_un_impedimento_no_deja_ni_un_borrador`;
  - `test_solo_se_publica_desde_main` y `test_el_modo_borrador_no_publica`;
  - `test_si_main_cambio_un_flujo_lo_dice`: GitHub responde 404 y el mensaje pide volver a correrlo;
  - las cuatro del foco de revisión.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.** No hay `make publicar`: nadie debe publicar por accidente desde su computador.
- [ ] **Paso 4: verificar.** `make check`. **Commit** `feat(publicacion): el release se publica completo o no se publica`.

### Task 4: Qué falló y qué hacer, sin mostrar datos

**Archivos:** crear `src/radar/resumen.py`, `tests/test_resumen.py`; modificar `src/radar/export/parquet.py`, `src/radar/extract/cliente.py`, `Makefile` (`make resumen`) y sus pruebas.

**Interfaces — produce:** `resumen(target: Path, base: Path) -> str`, en Markdown: cuántas pruebas pasaron, avisaron o detuvieron; por cada una que detuvo, su nombre, cuántas filas halló y **qué hacer**; la frescura de cada tabla y la tabla de calidad, plegada. De un error solo dice el modelo y la clase, como «Conversion Error».

| Parada a propósito | Qué hacer |
|---|---|
| `mart_modalidad_conocida` | Agregar la modalidad y su grupo a `mapa_modalidades.csv` |
| `dq_resultados_bajo_su_tope` | Mirar en la tabla de calidad cuál regla pasó. Si es un error de la fuente, esperar; si es permanente, subir su tope en `reglas_calidad.csv` y explicar por qué |
| `convierte` | La fuente cambió el formato de una columna: ajustar su macro en `limpieza.sql` |
| `mart_departamento_de_la_region` | Revisar `config/alcance.yml` |
| `FORMAS`, al exportar | Comprobar en SECOP II cómo escribe ahora sus enlaces e identificadores, y ajustar `FORMAS` en `parquet.py` |
| Cualquier otra | Correr `make pipeline` en el computador y mirar la prueba: ahí sí se ven las filas |

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_dice_que_prueba_detuvo_el_build_y_que_hacer`: un build de verdad sobre la muestra, sin «Contratación directa» en el mapa;
  - `test_un_error_de_dbt_no_muestra_el_dato`: el mensaje trae `Persona Ficticia Uno` y el resumen no;
  - `test_cada_ayuda_es_de_una_prueba_que_existe`;
  - `test_sin_build_lo_dice`: la extracción falló y dbt no corrió;
  - en la exportación, `test_un_error_de_duckdb_no_muestra_el_dato`, y el mensaje de `FORMAS` dice qué hacer; en el cliente, el 403 nombra también el *secret*.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check`. **Commit** `feat(resumen): qué falló y qué hacer, solo con conteos`.

### Task 5: El flujo

**Archivos:** reescribir `.github/workflows/actualizacion_semanal.yml`; crear `tests/test_flujos.py`.

- Dos horarios y `workflow_dispatch` con `hasta: comparar | borrador | publicar`. `concurrency` con un solo grupo y `cancel-in-progress: false`: una corrida nunca corta a otra.
- `construir` llama en orden a `make sal`, `extract`, `frescura`, `build`, `export` y `novedades`, con `DBT_LOG_LEVEL=none`. Aunque algo falle, escribe `make resumen` en la página de la corrida. `timeout-minutes: 120`, que se ajusta con lo que mida la Task 8.
- Los ocho Parquet pasan a `publicar` solo si la comparación no halló impedimentos, y nunca en el modo `comparar`. La base y `data/raw/` nunca salen de `construir`.
- `publicar` baja esos archivos, compara otra vez y publica. Instala las dependencias sin caché, porque puede escribir.

- [ ] **Paso 1: escribir las pruebas que fallan,** leyendo los YAML:
  - `test_las_acciones_van_fijadas_por_sha`, en todos los flujos;
  - `test_cada_secreto_llega_solo_a_sus_pasos`;
  - `test_solo_publicar_puede_escribir`;
  - `test_el_flujo_con_secretos_no_corre_en_pr`;
  - `test_entre_jobs_solo_pasan_los_ocho_parquet`;
  - `test_los_pasos_son_los_de_make_pipeline`, en el mismo orden;
  - `test_ningun_paso_falla_en_silencio`: sin `continue-on-error`, y un comando con `|` se detiene si falla su primera parte;
  - `test_una_corrida_no_corta_a_otra`.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar** y pasar `uvx zizmor .github/workflows`, un revisor de seguridad de flujos, una vez y sin dejarlo como dependencia.
- [ ] **Paso 4: verificar.** `make check`. **Commit** `ci(f6): actualización semanal`.

### Task 6: El cambio de año

**Archivos:** modificar `tests/test_foto.py`, `tests/test_pipeline.py`.

- [ ] **Paso 1:** `test_la_foto_del_4_de_enero[sin contratos|con uno]`: con fecha 2027-01-04, la partición de 2027 llega vacía o con un contrato; la foto, el build y la exportación terminan bien, y el contrato sale en el mensual de enero.
- [ ] **Paso 2:** si pasa a la primera, comprobar que la prueba sirve: debe fallar si el rango de años se queda en 2026.
- [ ] **Paso 3: verificar.** `make check`. **Commit** `test(extract): la foto de la primera semana de enero`.

### Task 7: La página de dbt

**Archivos:** crear `.github/workflows/docs.yml`; modificar `Makefile` (`make docs-sintetico`), `tests/test_flujos.py`, `tests/test_pipeline.py`.

- [ ] **Paso 1: escribir las pruebas que fallan:** `test_la_pagina_sale_de_la_muestra_inventada` (sin `.env` ni secretos) y `test_solo_se_publica_la_pagina` (la carpeta del artefacto es `data/ci/docs`, nunca `transform/target/`).
- [ ] **Paso 2: verificar que fallan. Paso 3: implementar.** `make docs-sintetico` usa la base de `make build-sintetico` y la misma revisión de `radar.documentacion`. Corre con cada cambio en `main`.
- [ ] **Paso 4 (tú):** encender Pages.
- [ ] **Paso 5: verificar.** `make check`. **Commit** `ci(docs): la documentación de dbt en GitHub Pages`.

### Task 8: Ensayos en GitHub

- [ ] **Paso 1: completo hasta un borrador.** `hasta=borrador` desde la rama, con la foto completa. Medir cada paso y poner `timeout-minutes` en el doble de lo medido o más.
- [ ] **Paso 2: que no se vio nada.** Sin sesión, el borrador da 404 y `latest` sigue siendo la v0.3.0. Bajar el registro completo y buscar en él, en el Mac, los nombres y documentos de la foto: cero coincidencias.
- [ ] **Paso 3: Linux da lo mismo que el Mac.** Bajar la foto completa en el Mac el mismo día y comparar los ocho archivos: ni una fila distinta.
- [ ] **Paso 4: otra vez,** para ver que borra el borrador anterior y crea uno nuevo.
- [ ] **Paso 5: el fallo provocado.** En una rama aparte, quitar «Contratación directa» de `mapa_modalidades.csv` y correrlo. Debe detenerse en el build; `publicar` no corre; no queda ni borrador; `latest` no cambia y el resumen dice qué hacer. Esta corrida es a mano y prueba la puerta de calidad; el aviso de una programada lo prueba el canario.
- [ ] **Paso 6:** ajustar los topes si lo medido lo pide, borrar los borradores y la rama del ensayo, y anotar los tiempos.

### Task 9: Documentos

- [ ] **Paso 1: crear** `docs/decisiones/ADR-006-publicacion-semanal.md` (dónde corre, etiquetas, topes, todo o nada, 60 días) y `docs/operacion.md`:
  - qué pasa cada lunes y **qué mirar el lunes por la tarde:** si la fecha de los datos no es de hoy, si hay una corrida programada en *Actions* y si el flujo sigue activo. Es la única forma de notar una corrida que nunca empezó;
  - cómo pausar, repetir o devolver, y qué hacer con cada fallo;
  - qué viene: los festivos de 2028, antes de octubre de 2027, y comprobar que el flujo siga activo 60 días después del último commit.
- [ ] **Paso 2: actualizar** README (cómo se actualiza y dos insignias: el estado de la última corrida, de GitHub, y el nombre del último release, que trae la fecha y dibuja shields.io, un servicio externo que solo lee lo público), `diseno_tecnico.md` (§6, §7, §10 y §12), `plan_de_trabajo.md`, ADR-005, `data/README.md`, `powerbi/README.md` (`latest` y las etiquetas `datos-*`) y el borrador de la bitácora. Versión 0.4.0 en `pyproject.toml` y `uv.lock`.
- [ ] **Paso 3: verificar.** `make check`. **Commit** `docs(f6): actualización semanal y cómo se opera`.

### Task 10: Revisiones, tu explicación y fusión

- [ ] **Paso 1: Codex** revisa `git diff main...HEAD`, solo de lectura. Se le pide buscar: datos o secretos en registros, resúmenes o artefactos; formas de publicar algo incompleto o viejo; permisos de más; pruebas que pasarían con el código roto; y documentos que contradicen el código. Cada corrección empieza por una prueba que falla con el código anterior.
- [ ] **Paso 2: la sesión principal** recibe el commit final. No se abre el PR hasta su respuesta. Si algo cambia en el flujo, se repite el ensayo hasta un borrador.
- [ ] **Paso 3 (tú):** responder con tus palabras lo de abajo. Va a la bitácora tal como lo escribas, y te digo qué corregir.
- [ ] **Paso 4:** PR con el milestone F6, CI en verde y `gh pr merge <n> --squash --author-email 354748412+francode8@users.noreply.github.com --match-head-commit <sha>`. Comprobar el autor en `main` y que la página de dbt abre.
- [ ] **Paso 5: la primera publicación,** a mano desde `main` con `hasta=publicar`. Bajar los ocho desde `latest`, abrirlos y comparar columnas y tipos con los de la v0.3.0.

### Task 11: Los dos lunes y la v0.4.0

- [ ] **Paso 1, 28-dic:** comprobar que salió sola: evento `schedule`, release `datos-2026-12-28`, *latest* y los ocho archivos de esa fecha.
- [ ] **Paso 2, 4-ene:** lo mismo con `datos-2027-01-04`, y que el mensual ya trae enero de 2027 si hubo firmas.
- [ ] **Paso 3:** PR de cierre con la evidencia de las dos corridas; v0.4.0 con `--latest=false`; comprobar que `latest` no cambió; cerrar el milestone y dejar las notas para la F7.

## Qué vas a poder explicar

- **Cron y zonas horarias:** por qué dice 11 y corre a las 6, y por qué no a la hora en punto (Task 5).
- **Secrets:** quién los ve, a qué paso llegan y qué pasa si se filtran (Tasks 1 y 5).
- **Para qué sirve una puerta de calidad** (Tasks 2, 4 y 8).
- **Qué pasa cuando algo falla,** en cada punto de la corrida (Tasks 3, 4 y 8).
- **Pregunta de entrevista:** *¿Cómo monitoreas un pipeline en producción?*

## Qué cambió al ejecutarlo

El plan quedó como lo aprobaste. Esto es lo que se hizo distinto, y por qué:

- **Cada paso tiene su límite de tiempo,** y no solo cada job. Lo medí en GitHub: a un job que pasa su límite lo da por cancelado, sin resumen. A un paso que pasa el suyo lo da por fallido, y el resumen sí sale.
- **Las corridas esperan en fila (`queue: max`).** Sin eso, GitHub solo deja una en espera: lanzar una a mano podía quitar de la fila el respaldo del lunes.
- **Un secreto vacío se avisa en la página de la corrida.** El token quedó vacío la primera vez y la corrida siguió en verde, con menos cuota.
- **Si subir un archivo falla, empieza otro borrador** en vez de repetir la petición: sin respuesta, no se sabe si quedó hecha.
- **Que la semana ya tenga datos no se sabe por la etiqueta.** El release tiene que estar completo, con una fecha que ya llegó, y `latest` tiene que llevar a él. Si lleva a otro, la corrida falla y dice cómo arreglarlo.
- **Cada control tiene su tope,** los tres en 1 %. Así, aceptar que la fuente retiró contratos no afloja el que mira la sal.
- **Un estado de contrato que no conocemos detiene la exportación.** Es texto libre de la fuente, y saldría tal cual en las novedades.
- **Ningún job usa caché,** y no solo el que publica: guardaría código que después corre con los secretos.
- **La página de dbt tiene su propia portada,** en español. La de fábrica no decía que los datos son inventados.
- **Hay un tercer horario, el martes a las 06:17.** El plan lo dejaba para cuando el archivo de prueba mostrara atrasos, y los mostró.
- **El motivo de un fallo sale en la página de la corrida,** también si no fue dbt. Antes, si fallaba «Exportar», el resumen decía que el build había terminado bien, y el motivo quedaba dentro del registro.
- **La revisión de Codex encontró 31 problemas** en toda la rama. Se corrigieron 26, y los otros 5 están en el PR con su motivo. Los que tocaban datos personales no se cumplían en la foto real: los ocho archivos traen las mismas filas que antes.
- **La segunda revisión, de otra sesión de Claude, dañó el código 105 veces** y encontró tres daños que ninguna prueba notaba. El peor habría borrado los releases ya publicados. Los tres ya tienen prueba.
