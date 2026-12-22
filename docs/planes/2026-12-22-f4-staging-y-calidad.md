# F4 · Staging y calidad de datos — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** que las cinco tablas queden limpias y con tipos, y que cada problema de calidad y cada registro excluido estén contados, explicados y vigilados en cada corrida.

**Arquitectura:** `make build` corre `dbt build`, que ahora arma cuatro capas:
1. **Seeds** (`transform/seeds/`): tablas pequeñas que se mantienen a mano y se versionan, como el salario mínimo o el grupo de cada modalidad.
2. **Staging** (`stg_secop__*`): una vista por tabla de la fuente, con tipos, nombres claros, relleno → nulo y NIT normalizado.
3. **Calidad** (`int_contratos__proceso`, `int_contratos__calidad`, `dq_resultados`): marca cada contrato con sus reglas Q y cuenta cada problema en una sola tabla.
4. **Mart** (`mart_contratos_mensual`): el mismo de la F2, con una guarda que detiene la publicación si aparece una modalidad sin clasificar.

**Stack:** el de la F3, sin dependencias nuevas: Python 3.13 · dbt-core 1.12.8 · dbt-duckdb 1.12.0 · duckdb 2.0.1 · pytest.

**Spec:** [plan de trabajo §5 F4](../plan_de_trabajo.md#f4--staging-y-calidad-semana-4--v020), [diseño técnico](../diseno_tecnico.md) (§6 seeds, §7 capas, §9 reglas Q, §10 calidad) y [perfilamiento §7](../perfilamiento.md).

## Hechos medidos al planear (foto completa del 22-dic-2026)

| Qué | Afectados | % |
|---|---|---|
| Q01 · fin antes del inicio | 23 contratos | 0,01 |
| Q02 · valor ≤ 0 | 654 contratos | 0,34 |
| Q03 · sin firma en un estado que debería tenerla | **0** | 0 |
| Q04 · sin modalidad | 23 contratos | 0,01 |
| Q05 · valor extremo | 191 contratos | 0,10 |
| Q06 · proveedor sin documento válido | 248 contratos | 0,13 |
| Contrato sin fecha de firma (fuera del mart) | 2.133 contratos | 1,10 |
| N02 · proveedor que no está en el registro | 2.943 contratos | 1,52 |
| N03 · código de proveedor repetido | 2 filas, 11 contratos | 0,00 |
| Contrato sin proceso | 41 contratos | 0,02 |
| Adición sin detalle en modificaciones | 6.136 de 164.558 | 3,73 |

- **Q03 da cero.** Los 2.133 contratos sin firma están en «enviado Proveedor» (1.558) o «En aprobación» (575): todavía no se firman. No es un error de datos, es una exclusión del mart.
- **Conversión.** Todas las fechas y los montos escritos convierten, salvo uno: tres filas de `valor_modificacion` dicen 287.977.824.202.578.611 pesos. No caben en `DECIMAL(18,2)` y hoy quedarían nulas sin aviso.
- **NIT.** 10 entidades (11.395 contratos) y 297 proveedores traen el NIT con el dígito de verificación pegado, y 78 proveedores aparecen de las dos formas. Otros 131 «NIT» de diez dígitos empiezan por 1: son cédulas. Ocho de ellas terminan, por casualidad, en un dígito de verificación válido.
- **Documentos.** Algunos contratos traen un nombre o un correo escrito en el campo del documento.
- **UNSPSC.** Los contratos usan 1.091 clases y 302 familias. 294 contratos dicen `UNSPECIFIED`.
- **dbt.** `source freshness` y las pruebas sobre la fuente funcionan con nuestro Parquet. Cuando una prueba falla, dbt imprime cuántas filas son, nunca las filas.
- **Mart actual:** 904 filas y 191.548 contratos. Sirve de referencia: al final debe quedar idéntico.

## Fuentes de los seeds (consultadas el 22-dic-2026)

| Seed | Fuente | ¿Se puede versionar? |
|---|---|---|
| `smmlv` | Un decreto por año, 2015–2026, leídos uno a uno: [2731/2014](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=60319), [2552/2015](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=67555), [2209/2016](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=78793), [2269/2017](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=84939), [2451/2018](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=89971), [2360/2019](https://normograma.mintic.gov.co/mintic/compilacion/docs/decreto_2360_2019.htm), [1785/2020](https://normograma.mintic.gov.co/mintic/compilacion/docs/decreto_1785_2020.htm), [1724/2021](https://normograma.mintic.gov.co/mintic/compilacion/docs/decreto_1724_2021.htm), [2613/2022](https://normograma.mintic.gov.co/mintic/compilacion/docs/decreto_2613_2022.htm), [2292/2023](https://normograma.mintic.gov.co/mintic/compilacion/docs/decreto_2292_2023.htm), [1572/2024](https://normograma.mintic.gov.co/mintic/compilacion/docs/decreto_1572_2024.htm) y [1469/2025](https://normograma.mintic.gov.co/mintic/compilacion/docs/decreto_1469_2025.htm) | Sí: son normas públicas |
| `ipc` | [DANE, «Índices – series de empalme»](https://www.dane.gov.co/index.php/estadisticas-por-tema/precios-y-costos/indice-de-precios-al-consumidor-ipc), enero de 2015 a noviembre de 2026 (base dic-2018 = 100) | Sí: sus [términos](https://www.dane.gov.co/index.php/terminos-y-condiciones) autorizan el uso si se cita la fuente con su texto |
| `festivos` | [Ley 51 de 1983](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=4954) y [Ley 2578 de 2026](http://www.secretariasenado.gov.co/senado/basedoc/ley_2578_2026.html), art. 6, que crea el del 9 de julio | Sí: son fechas |
| `ley_garantias` | [Ley 996 de 2005](https://normograma.mintic.gov.co/mintic/compilacion/docs/ley_0996_2005.htm), arts. 33 y 38, con las fechas de cada elección. Ver la tabla de la Task 1 | Sí |
| `mapa_modalidades`, `mapa_fases`, `reglas_calidad` | Propios | Sí |
| `unspsc` | **Nombres:** [SECOP I, `f789-7hwg`](https://www.datos.gov.co/d/f789-7hwg), que trae el grupo, la familia y la clase de cada proceso | Sí, con atribución: es CC BY-SA 4.0 |

**Por qué no el catálogo UNSPSC original.** Es del PNUD, que deja descargarlo pero no dice que se pueda redistribuir. Los términos de UNGM lo limitan al uso personal, y el clasificador de Colombia Compra dice «todos los derechos reservados». En cambio, Colombia Compra publica SECOP I con licencia abierta, y ahí vienen los nombres. En una muestra de 150 clases, las 150 tienen nombre.

## Decisiones de este plan (para tu revisión)

La 1 cambia el plan de trabajo; la 3, la 4 y la 5, el diseño técnico. Las demás precisan lo que no estaba escrito.

1. **Un solo PR, no dos.** El plan de trabajo preveía `feat/f4-staging` y `test/f4-calidad`. Propongo una rama, `feat/f4-staging-y-calidad`: la calidad no se puede revisar sin el staging, y `main` nunca tendría datos limpios sin sus pruebas. Los commits separan las dos partes.
2. **Power BI no nota nada.** `mart_contratos_mensual` conserva sus columnas, sus tipos y sus valores, incluido el texto «No Definido». Sigue sumando los valores extremos: la F4 los marca, y excluirlos de un indicador se decide en la F7.
3. **Cada regla avisa, y si se dispara, detiene** *(se agrega al diseño §10)*. `reglas_calidad` trae un tope por regla. Por ejemplo, hoy el 1,5 % de los contratos no encuentra su proveedor y el tope es 10 %. Si un día es el 60 %, algo se rompió en la fuente y no se debe publicar.
4. **UNSPSC con grupo, sin nombre de segmento** *(cambia el diseño §6 y §7)*. SECOP I no trae el nombre del segmento, pero sí el del grupo, como «Servicios». El código del segmento son los dos primeros dígitos de la clase.
5. **Festivos sin dependencia nueva** *(precisa el diseño §6)*. La librería `holidays` se usa una sola vez, fuera del proyecto, para generar el CSV. Una prueba los vuelve a calcular desde la ley y los compara.
6. **Dígito de verificación.** Se quita si viene después de un guion. Si viene pegado, solo cuando el NIT tiene diez dígitos, empieza por 8 o 9 y el último es de verdad su dígito de verificación. Así no se daña ninguna cédula.
7. **Un documento que no parece documento queda nulo en el staging** y se cuenta en Q06. Así, un nombre o un correo mal escrito no pasa a las capas siguientes.
8. **`valor_modificacion` usa `DECIMAL(24,2)`** para que quepa todo lo que trae la fuente. Los tres valores imposibles se marcan.
9. **La prueba «lo escrito convierte» cubre todas las columnas con tipo**, no solo la fecha de firma. Reemplaza a `stg_secop__contratos_fecha_de_firma_convierte`.
10. **`dq_resultados` no se publica todavía.** Vive en el warehouse y sus cifras van a `docs/calidad_datos.md`. Publicarla es de la F6, como dice `data/README.md`.
11. **Lo que falta por salir.** El decreto del salario mínimo de 2027 ($1.927.746, según la prensa) y el IPC de diciembre de 2026 no están publicados. Serán una línea nueva en su CSV.
12. **Ejecución:** la hago yo en esta sesión, con TDD, porque las tareas van en orden y comparten interfaces. Codex revisa toda la rama antes de publicar.

## Qué se publica y qué se descarga (lo autorizas al aprobar)

**Se publica:** la rama `feat/f4-staging-y-calidad` y su PR hacia `main`, en el milestone «F4 · Staging y calidad». Después de tu explicación y con el CI en verde, se fusiona con *squash* y el correo noreply. El release **v0.2.0**, con `mart_contratos_mensual.parquet`, sale solo después de la v0.1.0. Hoy solo existe `v0.1.0-rc.1`: si sigue así al terminar, la v0.2.0 queda preparada y sin publicar.

**No se publica:** nada de `data/`, `.env`, tokens, nombres ni documentos.

**Se descarga:**

| Qué | De dónde | Tamaño |
|---|---|---|
| `anex-IPC-Indices-nov2026.xlsx` | dane.gov.co | 40 KB |
| `holidays` 0.111 y sus dependencias, en un entorno temporal | PyPI (licencia MIT) | 2,4 MB |
| Nombres de 1.091 clases UNSPSC, con tu token | datos.gov.co, `f789-7hwg` | 1.091 consultas de una fila, unos 200 KB |

Además, se leen páginas de normas y circulares, sin guardarlas. No se vuelve a bajar la foto de SECOP II. Codex lee el código de la rama, como en las fases anteriores.

## Restricciones globales

- Rama `feat/f4-staging-y-calidad`, que nace de `main`. Commits pequeños con Conventional Commits en español y el trailer `Co-Authored-By` de Claude.
- `make check` en verde antes de cada commit. Las pruebas no salen a internet ni leen `data/`.
- Ningún registro se borra en silencio: se marca, se cuenta y se explica.
- Ningún nombre, documento, correo, token ni ruta local en pruebas, documentos, mensajes o registros del CI. Se escribe `<raíz-del-repo>`.
- Se habla de «alertas para revisión». Una regla Q marca un dato, no un contrato irregular.
- SQL en minúsculas y líneas de 100. `mart_contratos_mensual` cumple `EXPORTABLES` sin tocar `src/radar/export/parquet.py`.
- No se toca el worktree de la F2 ni su carpeta en `.superpowers/`.

## Foco de revisión

1. **Llega una modalidad que nadie ha clasificado.** Debe avisar en el staging y detener la publicación → Task 4 `test_una_modalidad_nueva_detiene_la_publicacion`.
2. **Un número o una fecha llega escrito de otra forma,** en cualquiera de las cinco tablas. No debe quedar nulo en silencio → Task 3 `test_un_valor_escrito_que_no_convierte_detiene_el_build`.
3. **Un problema conocido se dispara** (por ejemplo, cambian los códigos de proveedor) → Task 5 `test_una_regla_sobre_su_tope_detiene_el_build`.
4. **Una cédula de diez dígitos cuyo último dígito coincide con un dígito de verificación.** No debe perderlo → Task 2 `test_una_cedula_de_diez_digitos_no_pierde_el_ultimo`.
5. **Una tabla llega vacía,** como las adiciones de un año sin adiciones. No debe dividir por cero ni detener el build → Task 5 `test_una_tabla_vacia_no_rompe_la_calidad`.

---

### Task 1: Seeds de referencia

**Archivos:**
- Crear: `transform/seeds/{smmlv,ipc,festivos,ley_garantias,mapa_modalidades,mapa_fases}.csv`, `transform/seeds/_seeds.yml`, `tests/test_seeds.py`
- Modificar: `transform/dbt_project.yml` (`seed-paths` y tipos de cada columna)

**Interfaces — produce:**
- `smmlv`: `anio INTEGER, valor DECIMAL(18,2), norma, fuente_url, fecha_consulta DATE`;
- `ipc`: `mes DATE, indice DECIMAL(9,2)`. La cita del DANE va en `_seeds.yml`;
- `festivos`: `fecha DATE, nombre`. Dos festivos el mismo día van en una fila, separados por `; `;
- `ley_garantias`: `eleccion, restriccion, fecha_inicio DATE, fecha_fin DATE, fuente_url, fecha_consulta DATE, nota`. `restriccion` es `Contratación directa` (art. 33) o `Convenios interadministrativos` (art. 38);
- `mapa_modalidades`: `modalidad, grupo_modalidad`, con los 13 valores conocidos y los grupos `Competitiva`, `Directa`, `Régimen especial` y `Otra`;
- `mapa_fases`: `fase_fuente, fase`. Solo traduce y unifica mayúsculas; no junta fases distintas.

| Grupo | Modalidades |
|---|---|
| Competitiva | Licitación pública · Licitación pública Obra Publica · Selección Abreviada de Menor Cuantía · Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes · Selección abreviada subasta inversa · Concurso de méritos abierto · Mínima cuantía |
| Directa | Contratación directa · Contratación Directa (con ofertas) |
| Régimen especial | Contratación régimen especial · Contratación régimen especial (con ofertas) |
| Otra | Enajenación de bienes con subasta · Enajenación de bienes con sobre cerrado |

| Elección | Convenios (art. 38) | Contratación directa (art. 33) | Hasta | Fuente |
|---|---|---|---|---|
| Territoriales 2015 | 25-jun-2015 | — | 25-oct-2015 | CCE, Circular 19 de 2015 |
| Nacionales 2018 | 11-nov-2017 | 27-ene-2018 | 17-jun-2018 | [CCE, Circular 24 de 2017](https://normograma.mintic.gov.co/mintic/compilacion/docs/circular_ancp_0024_2017.htm) |
| Territoriales 2019 | 27-jun-2019 | — | 27-oct-2019 | Función Pública, conceptos de 2019 |
| Nacionales 2022 | 13-nov-2021 | 29-ene-2022 | 19-jun-2022 | [Circular Conjunta 100-006 de 2021](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=173606) |
| Territoriales 2023 | 29-jun-2023 | — | 29-oct-2023 | CCE, guía de 2023 |
| Nacionales 2026 | 8-nov-2025 | 31-ene-2026 | 21-jun-2026 | CCE, circulares 006 de 2025 y 001 de 2026 |
| Territoriales 2027 | 30-jun-2027 | — | 31-oct-2027 | Registraduría, calendario electoral de 2027 |

- [ ] **Paso 1: cerrar las fuentes.** Leer en una página oficial las fechas que hoy tengo por prensa o por un resumen: las segundas vueltas de 2018 y 2026, las circulares de 2015, 2019 y 2023 y el calendario de 2027. Una fila sin fuente oficial no entra, y te lo digo.
- [ ] **Paso 2: escribir las pruebas que fallan** en `test_seeds.py`. Cada una compara el CSV con algo independiente:
  - `test_smmlv_sube_lo_que_dice_cada_decreto`: años 2015–2026 sin huecos, y aumentos de 7,0 · 7,0 · 5,9 · 6,0 · 6,0 · 3,5 · 10,07 · 16,0 · 12,07 · 9,5 y 23,0 % (±0,05);
  - `test_ipc_da_las_variaciones_que_publica_el_dane`: 143 meses seguidos; dic-2018 = 100; nov-2026 varía 0,37 % en el mes, 6,33 % en el año y 6,62 % en doce meses (±0,01);
  - `test_festivos_son_los_que_manda_la_ley`: igual a la lista calculada en la prueba con la Pascua, los traslados al lunes de la Ley 51 y, desde 2026, el 9 de julio; 2015–2027, 234 fechas;
  - `test_ley_de_garantias_empieza_cuatro_meses_antes`: cada inicio es la fecha de su elección menos cuatro meses, y ningún periodo de la misma restricción se cruza con otro;
  - `test_mapa_de_modalidades`: 13 valores, sin repetir, en los cuatro grupos.
- [ ] **Paso 3: verificar que fallan.** `uv run pytest tests/test_seeds.py`.
- [ ] **Paso 4: escribir los seeds.** El XLSX del DANE se lee con la librería estándar, en el scratchpad. Los festivos salen de `uv run --isolated --no-project --with holidays==0.111`.
- [ ] **Paso 5: verificar.** `make check` en verde. **Commit** `feat(dbt): seeds de salario mínimo, IPC, festivos, Ley de Garantías y modalidades`.

### Task 2: Macros de limpieza y staging de contratos

**Archivos:**
- Crear: `transform/macros/limpieza.sql`, `transform/tests/generic/convierte.sql`, `tests/muestra_sintetica.py`, `tests/test_staging.py`
- Modificar: `stg_secop__contratos.sql`, `_secop__models.yml`, `_secop__sources.yml`, `mart_contratos_mensual.sql`, `transform/.sqlfluff`, `tests/conftest.py`, `tests/test_transform.py`
- Borrar: `transform/tests/stg_secop__contratos_fecha_de_firma_convierte.sql` (decisión 9)

**Interfaces — produce:**
- macros: `texto(x)`, `fecha(x)`, `fecha_utc(x)` (menos 5 h), `monto(x, precision=18)`, `entero(x)`, `si_no(x)`, `mayuscula_inicial(x)`, `nit(x)`, `documento(tipo, x)`, `aviso(url)`, `ultima_foto(tabla)` y `convertir(x, tipo)`, que escoge entre ellas. Relleno: `no definido`, `no provisto`, `sin descripción`, `no especificado`, `n/a` y `unspecified`;
- prueba genérica `convierte(tipo)`, sobre columnas de la fuente: devuelve lo que viene escrito en la última foto, no es relleno y no convierte;
- `stg_secop__contratos` con las 42 columnas de la lista blanca. Conserva el nombre de la fuente, salvo estos:

| Fuente | Staging |
|---|---|
| `proceso_de_compra` | `id_del_portafolio` (igual que en procesos) |
| `urlproceso` | `url_proceso`, y de ahí `aviso` |
| `codigo_de_categoria_principal` | `codigo_unspsc` (8 dígitos) y `clase_unspsc` (6) |
| `justificacion_modalidad_de` | `justificacion_modalidad` |
| `tipodocproveedor` | `tipo_documento_proveedor` |
| `liquidaci_n` · `el_contrato_puede_ser_prorrogado` | `tiene_liquidacion` · `puede_ser_prorrogado` |
| `duraci_n_del_contrato` | `duracion` y `unidad_de_duracion` (Horas, Días, Semanas, Meses, Años) |

- `tests/muestra_sintetica.py`: `MUESTRA: dict[str, list[dict[str, str]]]`, con un caso por regla y un comentario que dice cuál; `escribir_raw(raw: Path, filas: Mapping[str, list[dict[str, str]]], dia: str = "2026-12-21") -> None`, que siempre escribe las cinco tablas; y `python tests/muestra_sintetica.py <carpeta>`;
- fixture de sesión `build_sintetico -> Path`: un solo `dbt build` sobre `MUESTRA`, sin internet, para todas las pruebas que solo leen.

- [ ] **Paso 1: escribir las pruebas que fallan** en `test_staging.py`:
  - `test_cada_columna_del_alcance_llega_con_su_tipo[contratos]`: `calendar_date` → `TIMESTAMP`; `number` → `DECIMAL` o `BIGINT`, salvo los códigos, que son texto; ninguna columna se pierde;
  - `test_limpia_espacios`: `"  CO1.PCCNTR.1  "` y `" Contratación directa "` quedan sin espacios, y el mart los junta con su grupo;
  - `test_la_firma_conserva_la_hora`: `2025-03-31T23:59:59.999` sigue con esa hora en el staging;
  - `test_el_relleno_queda_nulo`, con las seis formas; `test_si_y_no_son_booleanos`, con `Si`, `SI`, `No` y `No Definido`;
  - `test_duracion_se_parte_en_numero_y_unidad`: `180 Dia(s)` → 180 y Días; `Dia(s)` → nulo y Días; `No definido` → nulos;
  - `test_nit_sin_digito_de_verificacion`: `9000000012`, `900.000.001-2` y `900000001` dan `900000001`; `9000000011` queda igual, porque su último dígito no es el de verificación; la cédula `10000001-4` da `10000001`;
  - `test_una_cedula_de_diez_digitos_no_pierde_el_ultimo`: la cédula ficticia `1000000010`, que termina en su propio dígito de verificación, queda igual aunque venga como «NIT»;
  - `test_un_documento_que_no_lo_es_queda_nulo`: un texto con letras, un correo ficticio y `No Definido`;
  - `test_el_estado_empieza_con_mayuscula`: `terminado` → `Terminado`;
  - `test_una_modalidad_sin_definir_sigue_saliendo_en_el_mart` como «No Definido».
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_staging.py`.
- [ ] **Paso 3: implementar.** `test_transform.py` pasa a esperar la prueba genérica en vez de la singular; sus demás casos no cambian y protegen el mart.
- [ ] **Paso 4: verificar.** `make check` en verde. **Commit** `feat(dbt): staging de contratos con todas sus columnas, tipos y relleno a nulo`.

### Task 3: Staging de procesos, adiciones, modificaciones y proveedores

**Archivos:** crear `stg_secop__{procesos,adiciones,modificaciones,proveedores}.sql`; modificar `_secop__sources.yml`, `_secop__models.yml`, `tests/muestra_sintetica.py`, `tests/test_staging.py`.

**Interfaces — produce:** cuatro vistas con todas las columnas de la lista blanca. Renombres:
- procesos: `entidad` → `nombre_entidad`, `departamento_entidad` → `departamento`, `fecha_de_publicacion_del` → `fecha_de_publicacion`, `fecha_de_ultima_publicaci` → `fecha_de_ultima_publicacion`, `fecha_de_recepcion_de` → `fecha_de_recepcion_de_respuestas`, `proveedores_unicos_con` → `proveedores_unicos_con_respuestas`, `urlproceso` → `url_proceso` y `aviso`;
- adiciones: `fecharegistro` → `fecha_registro`. Proveedores: `codigo` → `codigo_proveedor` y `espyme` → `es_pyme`.

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_cada_columna_del_alcance_llega_con_su_tipo`, ahora con las cinco tablas;
  - `test_cada_columna_con_tipo_tiene_su_prueba_de_conversion`: toda columna `calendar_date` o `number` de `alcance.yml`, salvo los códigos, tiene `convierte` en `_secop__sources.yml`;
  - `test_un_valor_escrito_que_no_convierte_detiene_el_build`, con una columna de cada tabla;
  - `test_las_horas_en_utc_pasan_a_colombia`: `2026-03-01T04:59:00` → `2026-02-28 23:59` en las seis columnas del diccionario, y `fecha_de_carga` y `proveedores.fecha_creacion` no cambian;
  - `test_un_proveedor_repetido_queda_una_vez`: gana la `fecha_creacion` más antigua, que es el primer registro, sin importar el orden de las filas;
  - `test_un_valor_de_modificacion_enorme_no_se_pierde`: `287977824202578611` llega completo;
  - `test_la_fase_queda_en_espanol`.
- [ ] **Paso 2: verificar que fallan.**
- [ ] **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check` y, sobre la foto real, `make build`. **Commit** `feat(dbt): staging de procesos, adiciones, modificaciones y proveedores`.

### Task 4: Pruebas que detienen, pruebas que avisan y la guarda del mart

**Archivos:** crear `transform/models/intermediate/int_contratos__proceso.sql` y su `.yml`, `transform/tests/{foto_de_una_sola_fecha,contratos_fechas_en_rango,contratos_valor_positivo}.sql`; modificar los `.yml` de staging y marts, `transform/dbt_project.yml`, `tests/test_transform.py`, `tests/test_exportacion.py`.

**Interfaces — produce:** `int_contratos__proceso` (`id_contrato, id_del_proceso, cruce`), con la regla de la F1: por aviso, por proceso único, ambiguo o sin proceso.

| Detiene | Avisa |
|---|---|
| Clave única y no nula en las cinco tablas: `id_contrato`, `id_del_proceso`, `identificador` (adiciones), `identificador` e `identificador_modificacion` (modificaciones) y `codigo_proveedor` | Modalidad, estado, tipo de documento, tipo de adición y estado de la modificación fuera de los valores conocidos |
| Toda adición y toda modificación encuentra su contrato | Contrato cuyo proveedor o cuyo proceso no aparece |
| Lo escrito convierte (`convierte`) | Valor ≤ 0; fechas fuera de 2015 a hoy + 10 años |
| Las cinco tablas son de la misma foto | Datos con más de 10 días (Task 7) |
| En el mart: departamento de la región Caribe, modalidad en `mapa_modalidades` (o «No Definido»), grano y conciliación | |

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_una_modalidad_nueva_detiene_la_publicacion`: avisa en el staging y falla en el mart. Un departamento fuera de la lista también falla, y esa lista es igual a `region_caribe` de `alcance.yml`;
  - `test_lo_que_avisa_no_detiene`: la muestra tiene un caso de cada aviso; el build termina bien y cada prueba sale como `warn`;
  - `test_una_adicion_sin_contrato_detiene_el_build` y `test_una_clave_repetida_detiene_el_build`, con cada tabla;
  - `test_fotos_de_distinta_fecha_detienen_el_build`;
  - `test_cada_contrato_encuentra_su_proceso`: los cuatro casos del cruce.
- [ ] **Paso 2: cubrir los ocho daños que la F2 no nota (M5 y M6).** Tres quedaron en la Task 2: los dos `trim` y la hora de la firma. Faltan:
  - `test_el_mart_separa_modalidades_y_cuenta_valores_iguales`: dos modalidades en el mismo mes y dos contratos del mismo valor en un grupo;
  - `test_las_pruebas_del_mart_detectan_el_dano`: con una fila repetida o un peso de más en la tabla del mart, `dbt test` falla en `mart_contratos_mensual_grano_unico` y en `mart_contratos_mensual_concilia_con_staging`;
  - `test_exportar_no_publica_si_la_relectura_no_coincide`: `exportar()` con `_verificar` en falla no deja ningún archivo.
- [ ] **Paso 3: verificar** que las nuevas fallan, y que las del paso 2 fallan al dañar el código a propósito.
- [ ] **Paso 4: implementar.** `make check` en verde. **Commit** `test(dbt): pruebas que detienen, pruebas que avisan y guarda antes de publicar`.

### Task 5: Reglas Q y `dq_resultados`

**Archivos:** crear `transform/seeds/reglas_calidad.csv`, `transform/models/intermediate/int_contratos__calidad.sql`, `transform/models/marts/dq_resultados.sql`, `transform/tests/{exclusiones_contadas,dq_resultados_bajo_su_tope}.sql`, `tests/test_calidad.py`; modificar los `.yml`, `tests/muestra_sintetica.py` y `Makefile` (`make calidad`: imprime `dq_resultados` con `dbt show`).

**Interfaces — produce:**
- `int_contratos__calidad`, una fila por contrato: `id_contrato` y los booleanos `q01` a `q06`;
- `reglas_calidad`: `regla, tabla, problema, tratamiento, tope_porcentaje`;
- `dq_resultados`, una fila por regla: `regla, tabla, problema, tratamiento, registros BIGINT, total BIGINT, porcentaje DECIMAL(5,2), tope_porcentaje DECIMAL(5,2), fecha_extraccion DATE`. Con `total` 0, el porcentaje es 0.

| Regla | Problema | Tratamiento | Tope |
|---|---|---|---|
| Q01 | Fin antes del inicio | Se marca | 1 % |
| Q02 | Valor ≤ 0 | Se marca | 2 % |
| Q03 | Sin firma en ejecución, modificado, cerrado, terminado, cedido o suspendido | Se marca | 1 % |
| Q04 | Sin departamento o modalidad | Se marca | 1 % |
| Q05 | Valor ≥ $100 mil millones o > percentil 99,9 | Se marca | 1 % |
| Q06 | Proveedor sin documento válido | Se marca | 1 % |
| E01 | Contrato sin fecha de firma, en cualquier estado | **Se excluye** del mart, que va por mes de firma | 5 % |
| N01 | Estado con otras mayúsculas | Se normaliza | — |
| N02 | Proveedor que no está en el registro | Se marca | 10 % |
| N03 | Código de proveedor repetido | **Se excluye** la repetición | 1 % |
| N04 | Proceso directo con contrato y `adjudicado` = No | Se documenta | — |
| N06 | Modificación no publicada con fecha de aprobación | Se documenta (se filtra en la F5) | — |
| N07 | Contrato sin proceso | Se marca | 5 % |
| N08 | Adición sin detalle en modificaciones | Se reporta | 15 % |
| N09 | Valor de modificación de 10.000 billones de pesos o más | Se marca | 1 % |
| N10 | Contrato sin código UNSPSC | Relleno a nulo | 5 % |
| N11 · N12 · N13 | Sin ciudad · sin tipo de adición · sin departamento del proveedor | Relleno a nulo | — |

El tope solo se revisa con 1.000 registros o más: en una muestra pequeña un porcentaje no dice nada.

- [ ] **Paso 1: escribir las pruebas que fallan** en `test_calidad.py`:
  - `test_dq_resultados_cuenta_cada_problema_de_la_muestra`: el diccionario completo `{regla: (registros, total)}`, exacto;
  - `test_cada_regla_tiene_su_resultado`: las mismas reglas en `reglas_calidad` y en `dq_resultados`;
  - `test_q03_solo_mira_estados_que_deberian_tener_firma`: sin firma, «Modificado» cuenta en Q03 y en E01, y «En aprobación» solo en E01;
  - `test_q05_usa_el_percentil_y_el_monto_fijo`: con valores de 1 a 2.001, marca 2.000 y 2.001; un contrato de $100 mil millones exactos también se marca;
  - `test_una_regla_sobre_su_tope_detiene_el_build`: 1.000 contratos, con 30 de valor cero (3 %);
  - `test_una_exclusion_sin_contar_detiene_el_build`: si se borra una fila del mart, falla `exclusiones_contadas`. Esa prueba exige, tabla por tabla, crudo = staging + excluidos y staging = mart + E01;
  - `test_una_tabla_vacia_no_rompe_la_calidad`.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check` en verde. Sobre la foto real, `dq_resultados` da las cifras de «Hechos medidos», que salieron de consultas aparte. **Commit** `feat(dbt): reglas Q01–Q06 y dq_resultados`.

### Task 6: Nombres UNSPSC

**Archivos:** crear `src/radar/semillas/__init__.py`, `src/radar/semillas/unspsc.py`, `transform/seeds/unspsc.csv`, `tests/test_semilla_unspsc.py`; modificar `_seeds.yml`, `_secop__models.yml`, `Makefile` (`make unspsc`), `tests/conftest.py`.

**Interfaces — produce:**
- `unspsc.csv`: `clase, nombre_clase, familia, nombre_familia, grupo, nombre_grupo`, ordenado por clase, solo con las clases de nuestros contratos;
- `clases_de_los_contratos(raw: Path) -> list[str]`;
- `completar(cliente: ClienteSocrata, clases: Iterable[str], archivo: Path) -> int`: pide solo las que faltan, una consulta por clase, y devuelve cuántas agregó. Agrupar en la API no sirve: esas consultas pasan de un minuto y se cortan;
- prueba `relationships` de `clase_unspsc` contra el seed, que avisa cuando aparece una clase nueva.

- [ ] **Paso 1: escribir las pruebas que fallan**, con la API falsa: `test_pide_solo_las_clases_que_faltan`, `test_quita_la_letra_del_nombre_del_grupo` (`[F] Servicios` → `F` y `Servicios`), `test_una_clase_sin_nombre_no_se_inventa` y `test_no_escribe_nada_si_la_api_falla`.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.**
- [ ] **Paso 4: generar el seed.** `make unspsc`, en segundo plano. Comprobar cuántas de las 1.091 clases quedan con nombre y, en 30 al azar, que no cambia entre filas.
- [ ] **Paso 5: verificar.** `make check` en verde. **Commit** `feat(dbt): nombres UNSPSC desde SECOP I, con su licencia`.

### Task 7: `dbt build` en el CI y frescura

**Archivos:** modificar `Makefile`, `.github/workflows/ci.yml`, `_secop__sources.yml`, `tests/test_pipeline.py`.

**Interfaces — produce:**
- `make build-sintetico`: escribe `MUESTRA` en `data/ci/raw` y corre `dbt build` sobre ella;
- en `ci.yml`, el paso «dbt build con datos sintéticos» va dentro del job «Hooks y pruebas», que ya es obligatorio;
- `make frescura`: `dbt source freshness`. `make pipeline` lo corre después de extraer, salvo con `ANIO`. Avisa a los 10 días y no detiene. Mira `ultima_actualizacion`, `fecha_de_ultima_publicaci`, `fecharegistro`, `fecha_version` y `proveedores.fecha_creacion`, sin contar fechas futuras.

- [ ] **Paso 1: escribir las pruebas que fallan:** `test_make_pipeline_corre_los_pasos_en_orden` (extract, frescura, build, export), `test_con_un_anio_no_mira_la_frescura`, `test_el_ci_corre_dbt_build` y `test_la_frescura_avisa_y_no_detiene` (una tabla de hace 11 días avisa, una de hace 9 pasa y una fecha futura no la tapa).
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check` y `make build-sintetico` en verde. Hoy, `make frescura` debe avisar solo por modificaciones, que en la fuente van atrasadas. **Commit** `ci: dbt build con datos sintéticos y frescura de las fuentes`.

### Task 8: Corrida completa y documentos

- [ ] **Paso 1: el mart no cambió.** Antes de la Task 2 se guarda en el scratchpad una copia del mart actual. Ahora, `EXCEPT ALL` en los dos sentidos da cero filas.
- [ ] **Paso 2:** `make build`, `make calidad` y `make export` sobre la foto real, y `make build ANIO=2025` sobre la de prueba.
- [ ] **Paso 3: pruebas sin red.** `make test` con la red bloqueada por el sistema (`sandbox-exec`).
- [ ] **Paso 4: escribir `docs/calidad_datos.md`,** con la prueba `test_el_documento_explica_cada_regla` primero (las reglas del seed y las del documento son las mismas): cómo se mide; la tabla de `dq_resultados` con su fecha; cada exclusión, con su razón; qué prueba detiene y cuál avisa; los seeds, su fuente, su licencia y cómo se actualizan; y los límites conocidos.
- [ ] **Paso 5: actualizar** `diseno_tecnico.md` (§6, §7, §10 y §12), `diccionario_datos.md` (renombres), `plan_de_trabajo.md`, `README.md`, `data/README.md` y el borrador de la bitácora.
- [ ] **Paso 6:** `make check` en verde. **Commit** `docs(f4): calidad de datos medida sobre la foto completa`.

### Task 9: Revisión independiente con Codex

- [ ] **Paso 1:** en segundo plano, `codex exec -s read-only` sobre `git diff main...HEAD`. El prompt pide buscar: filas perdidas o contadas dos veces; valores que quedan nulos sin aviso; pruebas que pasarían con el código roto; cifras o fuentes de los seeds que no cuadran; datos personales en pruebas, documentos o registros; y documentos que contradicen el código.
- [ ] **Paso 2:** clasificar cada hallazgo como «corregir» o «descartar con motivo».
- [ ] **Paso 3:** Codex corrige con `-s workspace-write`, con la prueba primero. Si se queda sin cuota, te aviso y sigo yo con el mismo método.
- [ ] **Paso 4: verificar cada corrección.** En un worktree temporal con el código anterior, la prueba nueva **falla**; en la rama, **pasa**. `make check` en verde.

### Task 10: Tu explicación, PR, fusión y v0.2.0

- [ ] **Paso 1 (tú):** responder con tus palabras lo de «Qué vas a poder explicar». Va a la bitácora tal como lo escribas, y te digo qué corregir.
- [ ] **Paso 2: poner la rama al día.** Si el cierre de la F2 ya está en `main`, traerlo y resolver los conflictos de documentos.
- [ ] **Paso 3: abrir el PR** con su milestone, la plantilla y la evidencia. `pyproject.toml` y `uv.lock` pasan a 0.2.0. Esperar el CI en verde.
- [ ] **Paso 4: fusionar.** `gh pr merge <n> --squash --author-email 354748412+francode8@users.noreply.github.com --match-head-commit <sha>`, y comprobar que el autor en `main` es el noreply.
- [ ] **Paso 5: v0.2.0.** Exportar desde `main` y preparar las notas con las filas, la fecha de los datos y el SHA-256. Si la v0.1.0 ya está publicada, publicar la v0.2.0 y comprobar que `releases/latest/download/mart_contratos_mensual.parquet` baja ese mismo archivo. Si no, dejar todo listo y decírtelo.
- [ ] **Paso 6: cerrar.** Borrar los temporales y dejar en las notas compartidas las decisiones y lo que quede diferido.

## Qué vas a poder explicar

- **La diferencia entre una prueba que detiene y una que avisa** (Tasks 4 y 5).
- **Por qué marcar los datos malos en lugar de borrarlos** (Task 5).
- **Qué es un seed** (Task 1).
- **`ref()` y el grafo de dependencias** (Tasks 2 a 5).
- **Pregunta de entrevista:** *¿Cómo sabes que tus números son correctos?*

## Qué cambió al ejecutarlo

El plan quedó como lo aprobaste. Esto es lo que se hizo distinto, y por qué:

- **Se leen más documentos (precisa la decisión 7).** La F1 solo aceptaba dígitos, puntos y guiones. Ahora valen las letras si el tipo no es cédula ni NIT, como en un pasaporte, y se quitan comas, espacios y un signo suelto al final. Q06 baja de 248 a 238 contratos.
- **El dígito de verificación también se quita de una cédula de once dígitos,** si el último de verdad lo es. Son 8 documentos; 3 de ellos aparecían dos veces, con él y sin él.
- **El staging no es 1 a 1 en proveedores (cambia el diseño §7).** El diseño dejaba los repetidos para los modelos intermedios; se quitan en `stg_secop__proveedores`, para que ninguna unión los multiplique, y los cuenta N03.
- **`convierte` cubre también los Sí/No, la duración y el NIT de la entidad,** no solo fechas y números: un «S» en vez de «Si» quedaría nulo igual.
- **Los nombres y textos pierden los espacios de más,** también los de adentro y los espacios duros. No cambia ninguna modalidad, departamento ni ID.
- **También avisan una fase y una modalidad de proceso desconocidas,** y no solo las de los contratos.
- **El rango de fechas se mide contra la fecha de la foto** y no contra hoy: el mismo crudo da siempre el mismo resultado.
- **Los modelos intermedios son tablas y no vistas.** El build real baja de 12 a 8 segundos.
- **`make calidad` usa un módulo pequeño (`radar.calidad`)** y no `dbt show`, que corta las tablas a seis columnas. Imprime Markdown para pegarlo en el documento.
- **Tratamientos con cinco palabras:** «se cuenta» reemplaza a «se documenta» y «se reporta». N02, N08 y N09 se cuentan y no se marcan, porque ninguna columna las señala.
- **Si la API falla, `make unspsc` guarda los nombres que ya trajo.** El plan decía no escribir nada, pero son unas mil consultas y datos.gov.co falló varias veces ese día.
- **La revisión de Codex volvió más estrictas varias pruebas.** Encontró 27 problemas en toda la rama: 23 se corrigieron, 2 quedaron explicados en los documentos y 2 quedan como están, con el motivo en el PR. Las cifras de la foto real no cambiaron. Lo que es distinto de este plan:
  - `make export` exige que el último `make build` haya terminado bien. Antes se podía exportar aparte un mart que las pruebas habían rechazado.
  - Lo que se leía a medias ahora detiene el build: una fecha con zona horaria, un entero con decimales, una duración que no se entiende completa y un NIT de entidad que no sea solo dígitos. Un código UNSPSC que no sea `V1.` y ocho dígitos queda nulo y cuenta en N10.
  - La fecha de la foto es la de contratos. Una tabla que hoy venga vacía queda vacía, y no trae las filas del día anterior.
  - El detalle de una adición (N08) también tiene que ser del mismo contrato, y Q03 no distingue mayúsculas.
  - El mart se compara con el staging grupo por grupo, y los modelos intermedios, contrato por contrato.
  - `make check` corre también `make build-sintetico`: ahora sí es lo mismo que el CI.
