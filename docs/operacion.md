# Cómo se opera la actualización semanal

Cada lunes, GitHub corre el flujo [Actualización semanal](https://github.com/francode8/radar-contratacion/actions/workflows/actualizacion_semanal.yml) y publica los datos nuevos. Esta guía dice qué mirar, qué hacer si algo falla y cómo detenerlo. El porqué de cada decisión está en el [ADR-006](decisiones/ADR-006-publicacion-semanal.md).

## Qué pasa cada lunes

1. **¿Hace falta?** Mira si esta semana ya tiene datos. Si los tiene, termina ahí.
2. **Bajar, construir y comparar.** Corre los mismos pasos de `make pipeline` y compara el resultado con los datos publicados.
3. **Publicar el release.** Compara otra vez, sube todos los Parquet a un borrador, comprueba que llegaron iguales y lo hace visible. Desde ese momento, `latest` lleva a ellos.

Tarda entre 20 minutos y una hora, casi todo en bajar la foto.

**Está programada tres veces,** en hora de Bogotá: el lunes a las 06:17, el lunes a las 12:17 y el martes a las 06:17. La primera que lo logra publica. Las demás ven que la semana ya tiene datos y terminan en segundos.

**GitHub no promete la hora.** Puede empezar muchas horas después, o perder alguna. Lanzarla a mano sí empieza en segundos.

**Un cambio que agrega un archivo a los que se publican no se fusiona un lunes.** Si entra después del release de ese día, al release le falta el archivo: la siguiente corrida de ese lunes falla y propone borrarlo. Si pasa, no lo borres. Sus datos están bien, y la corrida del martes publica todos los archivos.

**Si algo falla antes de publicar, no cambia nada.** Los datos anteriores siguen en `latest`, y GitHub te manda un correo. Si GitHub deja de responder justo al publicar, el error dice qué mirar.

## Qué mirar el lunes por la tarde

GitHub avisa cuando una corrida falla, pero no cuando nunca empieza. Por eso vale la pena mirar:

1. **La insignia «datos» del [README](../README.md).** Si dice `datos-` y la fecha de hoy, todo salió bien.
2. **Si no,** abre el [flujo](https://github.com/francode8/radar-contratacion/actions/workflows/actualizacion_semanal.yml):
   - si hay una corrida de hoy en rojo, ábrela: dice qué la detuvo;
   - si no hay ninguna, GitHub no la ha disparado. Puedes esperarla o [lanzarla a mano](#cómo-lanzarla-a-mano) con `hasta=publicar`: si después llega la programada, ve que la semana ya tiene datos y termina. Revisa también que el flujo no aparezca desactivado.
3. **Las novedades,** en la página de la corrida o en el [último release](https://github.com/francode8/radar-contratacion/releases/latest). Un salto grande no es un error, pero merece una mirada. Si dicen en negrita que cambiaron los contratos en prioridad Alta, sigue [estos pasos](#si-los-contratos-en-prioridad-alta-cambian-mucho).

## Qué hacer si falla

La página de la corrida dice qué la detuvo:

- **Si fue una prueba de dbt,** el resumen trae su nombre y qué hacer. El paso no muestra nada, para que el registro no traiga datos.
- **Si fue la comparación con la semana anterior,** el motivo está en las novedades.
- **Si fue otra cosa,** el mensaje está en *Annotations*.

**Hay dos formas de repetir,** y no son iguales:

- **Si el problema era de la fuente o de GitHub,** *Re-run jobs*, en la página de la corrida. Usa el mismo código de esa vez. Si lo que falló fue publicar, *Re-run failed jobs* solo sirve por un día: después se borran los Parquet de la corrida y hay que elegir *Re-run all jobs*.
- **Si corregiste algo en `main`,** una corrida nueva, que sí trae la corrección:

  ```bash
  gh workflow run actualizacion_semanal.yml -f hasta=publicar
  ```

| Qué dice | Qué pasó | Qué hacer |
|---|---|---|
| `mart_modalidad_conocida` | La fuente trae una modalidad nueva | Agregarla, con su grupo, a [`mapa_modalidades.csv`](../transform/seeds/mapa_modalidades.csv) en un PR, y lanzar una corrida nueva |
| `ind_proceso_esta_completo` | Falta o sobra un proceso en los indicadores. Casi siempre es una modalidad nueva en los procesos, y entonces también avisa `procesos_modalidad_conocida` | Lo mismo: agregarla a [`mapa_modalidades.csv`](../transform/seeds/mapa_modalidades.csv) |
| `dq_resultados_bajo_su_tope` | Un problema de calidad toca más registros de lo esperado | Ver cuál en la tabla de calidad. Si es un error pasajero de la fuente, esperar. Si es permanente, subir su tope en [`reglas_calidad.csv`](../transform/seeds/reglas_calidad.csv) y explicar por qué |
| `source_convierte_…` | La fuente cambió el formato de una columna | Ajustar su macro en [`limpieza.sql`](../transform/macros/limpieza.sql) |
| Otra prueba | Algo que no se esperaba | Correr `make pipeline` en el computador y mirar la prueba: ahí sí se ven las filas |
| «La fuente cambió las columnas» | Se quitó o se renombró una columna que usamos | Actualizar [`alcance.yml`](../config/alcance.yml) y el [diccionario](diccionario_datos.md) |
| «no tiene la forma que debe tener» | La fuente cambió cómo escribe un enlace o un código, o trae un estado de contrato nuevo | Mirarlo en SECOP II y ajustar `FORMAS`, en [`parquet.py`](../src/radar/export/parquet.py) |
| «trae un correo, un número largo, o el nombre…» | Un dato personal llegó a una columna que se publica | No forzarlo. Revisar el modelo según el [ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md) |
| «Cambió la clave del proveedor» | La sal es otra | Volver a guardar el secreto `SAL_SEUDONIMOS` con la del gestor de contraseñas |
| «Ya no están … contratos» | La fuente estaba a medias, o los retiró | Repetir al día siguiente. Si siguen faltando, ver [abajo](#si-de-verdad-faltan-contratos) |
| «Rechazó el token» | El secreto `SOCRATA_APP_TOKEN` no sirve | Volver a guardarlo |
| «respondió 500» o «503», «falló la conexión» o «has timed out» | La fuente o GitHub están caídos, o muy lentos | Nada: la siguiente programada lo intenta otra vez. Si tampoco puede, repetir al día siguiente |
| «ya está publicado, pero le falta …» | Casi siempre, un cambio que agrega un archivo entró a `main` después del release de ese día | No borrarlo, aunque el mensaje lo proponga: sus datos están bien, y una corrida de otro día publica todos los archivos. Solo si alguien quitó un archivo a mano, hacer lo que dice el mensaje |
| «ya está publicado, pero no se pudo comprobar» | Los datos salieron, pero `latest` tardó en cambiar | No repetir. El mensaje dice qué mirar |
| «no se sabe si … quedó publicado» | GitHub dejó de responder justo al publicar | Mirar en los [releases](https://github.com/francode8/radar-contratacion/releases) cuál dice «Latest» antes de repetir |
| «latest lleva a …» | Los datos de la semana salieron, pero alguien marcó otro release como *latest* | Si no fue a propósito, correr el comando del mensaje |
| «Ya existe la etiqueta» | Quedó de un release borrado o sin terminar | Borrarla con el comando del mensaje y repetir |

### Si de verdad faltan contratos

La descarga ya compara sus filas con el conteo de la fuente. Si faltan contratos, es que la fuente tampoco los tenía en ese momento.

1. Espera a que publique otra versión. Lo hace cada madrugada.
2. Lanza una corrida con `hasta=comparar`.
3. Si siguen faltando, la fuente los retiró. Haz un PR que explique cuántos son y por qué se acepta, y sube solo el tope de `contratos`. Está en dos sitios: `TOPES`, en [`novedades.py`](../src/radar/publicacion/novedades.py), y `test_los_topes_de_hoy`, en [`test_novedades.py`](../tests/test_novedades.py).
4. Publica y vuelve a dejarlo en 1.

Los otros dos topes no se tocan. El de `claves` es el que nota si la sal cambió.

### Si los contratos en prioridad Alta cambian mucho

Si cambian más de un 30 %, las novedades lo dicen en negrita, y los datos salen igual. El conteo es de todos los años, así que de una semana a otra casi no se mueve: un cambio así suele venir de una regla o de la fuente, y no de los contratos. Mira, en este orden:

1. **¿Entró a `main` otra versión de una regla, un umbral o un seed?** El PR dice cuántas alertas iban a cambiar. Si coincide, no hay nada que hacer.
2. **¿Cambió la fuente?** Compara la tabla de calidad de las dos corridas. Si faltan modificaciones, por ejemplo, R01 y R02 no se pueden evaluar, y las Altas bajan.
3. **¿Qué regla fue?** Baja las alertas de la semana anterior y las de esta, y cuéntalas:

   ```bash
   gh release download datos-AAAA-MM-DD --pattern fct_alertas.parquet --output data/antes.parquet
   ```

   ```bash
   gh release download --pattern fct_alertas.parquet --output data/ahora.parquet
   ```

   ```bash
   uv run --locked python -c "import duckdb; duckdb.sql(\"select regla_key, count(*) filter (filename like '%antes%') as antes, count(*) filter (filename like '%ahora%') as ahora from read_parquet(['data/antes.parquet', 'data/ahora.parquet'], filename = true) group by regla_key order by regla_key\").show()"
   ```

4. **Abre en SECOP II cinco de las que aparecieron o se fueron.** Si el expediente dice lo mismo que la alerta, el cambio es real. Si no, [devuelve la publicación](#cómo-pausarla-cortarla-o-devolver-una-publicación) y corrige la regla.

Si alguien avisa que una alerta está mal, es lo mismo: se mira el expediente y, si tiene razón, se corrige la regla y no solo ese contrato.

## Cómo lanzarla a mano

En GitHub: *Actions → Actualización semanal → Run workflow*. O desde la terminal:

```bash
gh workflow run actualizacion_semanal.yml -f hasta=comparar
```

| `hasta` | Qué hace |
|---|---|
| `comparar` | Todo, menos publicar. No deja archivos. Es lo que pasa si no eliges nada |
| `borrador` | Además deja el release en un borrador, que solo ve quien puede escribir en el repositorio |
| `publicar` | Lo publica. Solo funciona desde `main` |

A mano trabaja aunque la semana ya tenga datos. Si la foto es de un día ya publicado, no publica otra vez.

Va una corrida a la vez: si hay otra trabajando, la tuya espera su turno.

En tu computador, `make pipeline`, `make resumen` y `make novedades` hacen lo mismo y nunca publican.

## Cómo pausarla, cortarla o devolver una publicación

- **Pausarla:** `gh workflow disable actualizacion_semanal.yml`. Vuelve con `gh workflow enable actualizacion_semanal.yml`.
- **Cortar una corrida:** *Cancel workflow*, en su página. Hasta el último paso, `latest` no cambia. Si queda un borrador, la siguiente lo borra.
- **Devolver una publicación,** en este orden:
  1. Pausarla. Si no, la siguiente programada ve la semana sin datos y publica otra vez lo mismo.
  2. `gh release edit <etiqueta anterior> --latest`
  3. `gh release delete datos-AAAA-MM-DD --cleanup-tag`
  4. Si salió un dato personal, borrar también la corrida que lo bajó: `gh run delete <número>`. Con ella se van su registro, su resumen y los archivos que guarda por un día.
  5. Corregir el problema y volver a activarla.

Lo que alguien ya descargó no se puede recuperar.

## Los correos y los secretos

- El correo le llega a la cuenta que cambió por última vez el horario. Se activa en GitHub, en *Settings → Notifications → Actions*.
- Los secretos están en *Settings → Secrets and variables → Actions* del repositorio. `gh secret set SAL_SEUDONIMOS` pide el valor y no lo muestra.
- Si la página de una corrida avisa «Sin SOCRATA_APP_TOKEN», ese secreto quedó vacío. La corrida funciona igual, con menos cuota.
- Los registros, los resúmenes y los artefactos los ve cualquiera con cuenta de GitHub. Por eso solo llevan conteos y los Parquet que se publican.

## Qué viene

| Cuándo | Qué hacer | Por qué |
|---|---|---|
| Cada mes, después del boletín del IPC | Agregar una línea a [`ipc.csv`](../transform/seeds/ipc.csv), en un PR: el primer día del mes y su índice. Está en [dane.gov.co](https://www.dane.gov.co), en «Índices, serie de empalme». Lo haces tú: nada lo trae solo. El de diciembre sale hacia el 8 de enero | Los pesos constantes lo necesitan. Si se olvida, nada se detiene: ese mes usa el último índice, las filas dicen «IPC provisional» y la página de la corrida lo recuerda (`ipc_al_dia`) |
| En los últimos días de diciembre, cuando salga el decreto del salario mínimo | Agregar la fila del año siguiente a [`smmlv.csv`](../transform/seeds/smmlv.csv), en un PR, con el decreto y su enlace. Lo haces tú: nada lo trae solo | Las reglas de alerta miden en salarios mínimos. Si se olvida, nada se detiene: los contratos del año nuevo usan el último y la página de la corrida lo recuerda (`smmlv_al_dia`) |
| Cada diciembre, o cuando avise `umbrales_valor_al_dia` | Correr `make build` y `make umbrales`. En [`reglas_alerta.csv`](../transform/seeds/reglas_alerta.csv), dejar la fila de R08 con `vigente` en `false` y agregar otra igual con la versión siguiente. Después, `make build` otra vez y un PR que diga cuántas alertas cambian | R08 compara cada contrato con los parecidos, y esa comparación está fija para que una alerta no aparezca ni desaparezca sola. Si se olvida, nada se detiene: sigue comparando con la de antes |
| Antes de octubre de 2027 | Agregar los festivos de 2028 a [`festivos.csv`](../transform/seeds/festivos.csv) y mover `calendario_hasta` en [`dbt_project.yml`](../transform/dbt_project.yml) | Cuando más del 1 % de los contratos termina después del calendario, el build se detiene. En 2025, eso habría pasado en octubre |
| Al cumplir 60 días sin commits | Comprobar que el flujo siga activo | GitHub apaga los horarios de un repositorio sin actividad. Publicar un release parece contar, pero no está escrito |
| Cada mes | Fusionar el PR de Dependabot, si el CI pasa | Mantiene al día las acciones que usan los flujos |
