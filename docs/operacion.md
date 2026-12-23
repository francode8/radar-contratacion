# Cómo se opera la actualización semanal

Cada lunes a las 06:17 de Bogotá, GitHub corre el flujo [Actualización semanal](https://github.com/francode8/radar-contratacion/actions/workflows/actualizacion_semanal.yml) y publica los datos nuevos. Esta guía dice qué mirar, qué hacer si algo falla y cómo detenerlo. El porqué de cada decisión está en el [ADR-006](decisiones/ADR-006-publicacion-semanal.md).

## Qué pasa cada lunes

1. **¿Hace falta?** Mira si esta semana ya tiene datos. Si los tiene, termina ahí.
2. **Bajar, construir y comparar.** Corre los mismos pasos de `make pipeline` y compara el resultado con los datos publicados.
3. **Publicar el release.** Compara otra vez, sube los ocho Parquet a un borrador, comprueba que llegaron iguales y lo hace visible. Desde ese momento, `latest` lleva a ellos.

A las 12:17 corre otra vez. Si la primera publicó, termina en segundos. Si no, lo intenta de nuevo.

**Si algo falla, no se publica nada.** Los datos anteriores siguen en `latest`, y GitHub te manda un correo.

## Qué mirar el lunes por la tarde

GitHub avisa cuando una corrida falla, pero no cuando nunca empieza. Por eso vale la pena mirar:

1. **La insignia «datos» del [README](../README.md).** Si dice `datos-` y la fecha de hoy, todo salió bien.
2. **Si no,** abre el [flujo](https://github.com/francode8/radar-contratacion/actions/workflows/actualizacion_semanal.yml):
   - si hay una corrida de hoy en rojo, ábrela: dice qué la detuvo;
   - si no hay ninguna, GitHub no la disparó. Lánzala a mano y revisa que el flujo no aparezca desactivado.
3. **Las novedades,** en la página de la corrida o en el [último release](https://github.com/francode8/radar-contratacion/releases/latest). Un salto grande no es un error, pero merece una mirada.

## Qué hacer si falla

El paso en rojo dice dónde se detuvo. Si fue una prueba de dbt, el paso no muestra nada, para que el registro no traiga datos: su nombre y qué hacer están en el resumen, en la página de la corrida.

| Qué dice | Qué pasó | Qué hacer |
|---|---|---|
| `mart_modalidad_conocida` | La fuente trae una modalidad nueva | Agregarla, con su grupo, a [`mapa_modalidades.csv`](../transform/seeds/mapa_modalidades.csv) en un PR, y repetir la corrida |
| `dq_resultados_bajo_su_tope` | Un problema de calidad toca más registros de lo esperado | Ver cuál en la tabla de calidad. Si es un error pasajero de la fuente, esperar. Si es permanente, subir su tope en [`reglas_calidad.csv`](../transform/seeds/reglas_calidad.csv) y explicar por qué |
| `source_convierte_…` | La fuente cambió el formato de una columna | Ajustar su macro en [`limpieza.sql`](../transform/macros/limpieza.sql) |
| Otra prueba | Algo que no se esperaba | Correr `make pipeline` en el computador y mirar la prueba: ahí sí se ven las filas |
| «La fuente cambió las columnas» | Se quitó o se renombró una columna que usamos | Actualizar [`alcance.yml`](../config/alcance.yml) y el [diccionario](diccionario_datos.md) |
| «no tiene la forma que debe tener» | La fuente cambió cómo escribe un enlace o un código | Mirarlo en SECOP II y ajustar `FORMAS`, en [`parquet.py`](../src/radar/export/parquet.py) |
| «trae un correo, un número largo, o el nombre…» | Un dato personal llegó a una columna que se publica | No forzarlo. Revisar el modelo según el [ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md) |
| «Cambió la clave del proveedor» | La sal es otra | Volver a guardar el secreto `SAL_SEUDONIMOS` con la del gestor de contraseñas |
| «Ya no están … contratos» | La fuente respondió a medias, o los retiró | Repetir en unas horas. Si siguen faltando, ver [abajo](#si-de-verdad-faltan-contratos) |
| «Rechazó el token» | El secreto `SOCRATA_APP_TOKEN` no sirve | Volver a guardarlo |
| «respondió 500» o «503», «falló la conexión» o «has timed out» | La fuente o GitHub están caídos, o muy lentos | Nada: el respaldo lo intenta otra vez. Si tampoco puede, repetir al día siguiente |
| «ya está publicado, pero no se pudo comprobar» | Los datos salieron, pero `latest` tardó en cambiar | No repetir. El mensaje dice qué mirar |

### Si de verdad faltan contratos

Compara el total de la fuente con el que dice la corrida. [Esta consulta](https://www.datos.gov.co/resource/jbjy-vk9h.json?$select=count(*)&$where=departamento=%27Atl%C3%A1ntico%27) da el de hoy, y puede tardar medio minuto.

- **Si la fuente tiene más,** respondió a medias: repite la corrida.
- **Si son iguales,** la fuente los retiró. Sube `TOPE_PORCENTAJE`, en [`novedades.py`](../src/radar/publicacion/novedades.py), con un PR que explique cuántos son y por qué se acepta. Publica y vuelve a dejarlo en 1.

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

En tu computador, `make pipeline`, `make resumen` y `make novedades` hacen lo mismo y nunca publican.

## Cómo pausarla, cortarla o devolver una publicación

- **Pausarla:** `gh workflow disable actualizacion_semanal.yml`. Vuelve con `gh workflow enable actualizacion_semanal.yml`.
- **Cortar una corrida:** *Cancel workflow*, en su página. Hasta el último paso, `latest` no cambia. Si queda un borrador, la siguiente lo borra.
- **Devolver una publicación,** en este orden:
  1. Pausarla. Si no, el respaldo del mismo lunes ve la semana sin datos y publica otra vez lo mismo.
  2. `gh release edit <etiqueta anterior> --latest`
  3. `gh release delete datos-AAAA-MM-DD --cleanup-tag`
  4. Corregir el problema y volver a activarla.

Lo que alguien ya descargó no se puede recuperar.

## Los correos y los secretos

- El correo le llega a la cuenta que cambió por última vez el horario. Se activa en GitHub, en *Settings → Notifications → Actions*.
- Los secretos están en *Settings → Secrets and variables → Actions* del repositorio. `gh secret set SAL_SEUDONIMOS` pide el valor y no lo muestra.
- Si la página de una corrida avisa «Sin SOCRATA_APP_TOKEN», ese secreto quedó vacío. La corrida funciona igual, con menos cuota.
- Los registros, los resúmenes y los artefactos los ve cualquiera con cuenta de GitHub. Por eso solo llevan conteos y los ocho Parquet que se publican.

## Qué viene

| Cuándo | Qué hacer | Por qué |
|---|---|---|
| Antes de octubre de 2027 | Agregar los festivos de 2028 a [`festivos.csv`](../transform/seeds/festivos.csv) y mover `calendario_hasta` en [`dbt_project.yml`](../transform/dbt_project.yml) | Cuando más del 1 % de los contratos termina después del calendario, el build se detiene. En 2025, eso habría pasado en octubre |
| Al cumplir 60 días sin commits | Comprobar que el flujo siga activo | GitHub apaga los horarios de un repositorio sin actividad. Publicar un release parece contar, pero no está escrito |
| Cada mes | Fusionar el PR de Dependabot, si el CI pasa | Mantiene al día las acciones que usan los flujos |
