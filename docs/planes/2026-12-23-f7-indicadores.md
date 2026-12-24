# F7 · Indicadores — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** que los indicadores I01 a I11 queden calculados, probados y explicados, y que cada cifra diga sobre cuántos contratos se calculó o por qué no se muestra.

**Arquitectura:**
1. `fct_contratos` gana dos columnas: el valor en pesos constantes y la marca de valor extremo.
2. Dos intermedios preparan la cuenta: a qué ámbito pertenece cada contrato y qué parte del valor tiene cada proveedor.
3. Dos tablas nuevas en `marts/indicadores/` guardan el resultado: `ind_entidad_anual` e `ind_proceso`.
4. `make export` las publica con las demás. `docs/indicadores.md` explica cada una, con un ejemplo comprobado desde el Parquet crudo.

**Stack:** el de la F6 y una dependencia nueva, solo para las pruebas: `pytest-xdist`.

**Spec:** [plan de trabajo §5 F7](../plan_de_trabajo.md#f7--indicadores-semana-6) y [diseño técnico](../diseno_tecnico.md) (§7 modelo, §8 indicadores, §10 pruebas, §11 privacidad y lenguaje, §13 Power BI).

## Qué empezaría a publicarse solo cada lunes (lo autorizas al aprobar)

| Archivo | Qué trae | Filas hoy | Peso |
|---|---|---:|---:|
| `ind_entidad_anual.parquet` (nuevo) | Los indicadores I01 a I08 e I10 de cada entidad y año | 41.861 | 0,3 MB |
| `ind_proceso.parquet` (nuevo) | Cada proceso competitivo que terminó en contrato, con sus oferentes, su ventana de ofertas y su enlace | 9.563 | 0,1 MB |
| `fct_contratos.parquet` (ya sale) | Dos columnas más: `valor_contrato_constante` y `valor_extremo` | 193.681 | |

- El release pasa de ocho archivos a diez. Empieza con la primera corrida después de fusionar.
- Ninguno trae el nombre ni el documento de un proveedor. `ind_proceso` trae el identificador y el enlace del proceso: con ellos cualquiera abre SECOP II, igual que hoy con los de cada contrato ([ADR-005](../decisiones/ADR-005-seudonimos-para-las-personas.md)).
- Cada fila se puede unir al nombre de su entidad pública, que ya sale en `dim_entidad`. No hay orden de mayor a menor ni etiquetas como «alta» o «mala».
- También se publican la rama y su PR hacia `main`. No hay versión de código: la v0.5.0 es de la F8.

**Qué necesito de ti:** la aprobación de este plan (dada el 23-dic-2026), tus respuestas a las preguntas del final, tu visto bueno para fusionar y, desde enero, una línea al mes en `ipc.csv`.

## El grano de cada tabla

| Tabla | Una fila es… | Clave | Se publica |
|---|---|---|---|
| `ind_entidad_anual` | una medida de una entidad, en un año y un ámbito | `entidad_key`, `anio`, `ambito`, `medida` | Sí |
| `ind_proceso` | un proceso competitivo que terminó en contrato | `id_del_proceso` | Sí |
| `int_contratos__ambito` | un contrato firmado, en cada ámbito al que pertenece | `id_contrato`, `ambito` | No |
| `int_proveedores__participacion` | un proveedor de una entidad, en un año y un ámbito | `entidad_key`, `anio`, `ambito`, `proveedor_key` | No |

**Cómo se lee una fila de `ind_entidad_anual`** (cifras inventadas):

| anio | ambito | indicador | medida | numerador | denominador | valor | n_base | n_total | nota |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| 2025 | Todos | I07 | `razon_adiciones` | 120 | 1.000 | 0,12 | 85 | 100 | |
| 2025 | Sin prestación de servicios | I07 | `razon_adiciones` | 40 | 300 | | 12 | 15 | Menos de 30 contratos |

La primera dice: las adiciones suman el 12 % del valor inicial, calculado con los 85 contratos que tienen ese dato, de 100. La segunda se queda y explica por qué no muestra el valor.

### Las medidas

| Indicador | `medida` | Cuenta | Unidad |
|---|---|---|---|
| I01 | `contratos` · `valor` · `valor_constante` | Conteo y sumas | contratos · pesos |
| I02 | `pct_contratos_directa` · `pct_valor_directa` | Lo directo ÷ el total | participación |
| I03 | `pct_contratos_regimen_especial` · `pct_valor_regimen_especial` | Lo de régimen especial ÷ el total | participación |
| I04 | `oferentes_promedio` · `pct_un_oferente` | Oferentes, o procesos con uno solo ÷ procesos con ese dato | oferentes · participación |
| I05 | `pct_mayor_proveedor` · `pct_cinco_mayores` | Lo del mayor, o de los cinco mayores ÷ el valor total | participación |
| I06 | `hhi` | Σ (participación × 100)² | puntos |
| I07 | `pct_contratos_con_adicion` | Contratos cuyo valor subió ÷ contratos con valor inicial conocido | participación |
| I07 | `razon_adiciones` · `razon_reducciones` | Lo que subió, o lo que bajó ÷ el valor inicial | razón |
| I08 | `pct_contratos_con_dias` · `razon_dias` | Contratos con días adicionados ÷ contratos con plazo conocido · días adicionados ÷ plazo inicial | participación · razón |
| I10 | `pct_contratos_diciembre` · `pct_valor_diciembre` | Lo firmado en diciembre ÷ el año | participación |
| I10 | `pct_contratos_vispera_garantias` · `pct_valor_vispera_garantias` | Lo firmado antes de la restricción ÷ el año | participación |

I09 es la columna `ventana_dias` de `ind_proceso`. I11 no se publica (decisión 12) e I12 es de la F8.

## Hechos medidos al planear (foto del 22-dic-2026)

> **Corregido al ejecutar (23-dic-2026).** Todas las cifras se volvieron a calcular, y cuatro cambian:
> - El +65 % de las 25 entidades es de una sola. Las otras 24, juntas, firman lo mismo (−1 %). El tercer hallazgo se escribió con esa corrección.
> - Los consorcios y las uniones temporales firman 879 contratos (18,2 % del valor), no 705.
> - Los contratos sin nada facturado son el 23,4 %, no el 24 %.
> - `ind_proceso` pesa 0,25 MB, no 0,1.

Las cifras del encargo se repiten en mi build. Esto es lo que agregué o corrige algo:

- **El crecimiento no es solo adopción.** De 2021 a 2026 (hasta el 22 de diciembre) los contratos firmados pasan de 20.685 a 39.786 y las entidades, de 48 a 80. Pero las 25 entidades que contratan todos los años desde 2020 también firman más: de 15.494 a 25.553 (+65 %). Lo que no crece es su valor en pesos constantes y sin extremos: baja 4 %.
- **La directa se adelanta, no aumenta.** En 2022 y 2026, el 55 % y el 49 % de los contratos directos del año se firmaron en enero, y de febrero a junio, el 6 % y el 3 %. En los demás años, enero pesa entre 9 % y 15 %. El primer semestre completo pesa 61 % y 52 %, dentro de lo de los demás años (42 % a 65 %).
- **Los extremos son 191 contratos, y los firmados suman el 41,5 % del valor.** En 183, el valor adjudicado o el precio base de su proceso es parecido (entre la mitad y el doble). En los otros 8 es distinto o no se sabe: son los primeros por mirar en SECOP II.
- **Un índice atrasado mueve poco.** En los últimos tres años, el IPC cambió 0,4 % en un mes típico y 1,2 % en el que más.
- **Multiplicar un valor por el índice se desborda** en `DECIMAL(18,2)`, y DuckDB detiene el build. Hay que convertir antes.
- **Los 9.563 procesos competitivos tienen una sola entidad, una modalidad y un número de oferentes,** aunque 288 tengan varios contratos. Todos traen su enlace. Dos cierran antes de publicarse y uno no dice cuándo cierra.
- **La foto llega con unos días de atraso:** en la del 22 de diciembre, la última firma es del 17.
- **Agregar un mes al seed `ipc` hoy daña una prueba,** que exige 143 meses exactos. Si no se cambia, actualizarlo cada mes no sería una línea.
- **Las pruebas:** son 1.073 y suman 449 segundos en el Mac. En cuatro procesos a la vez tardan 124.

## Decisiones de este plan (para tu revisión)

1. **Una tabla larga en vez de dos anchas** *(cambia el plan de trabajo: `ind_concentracion` no se crea)*. Cada medida ocupa una fila, con su numerador, su denominador, su base y su nota.
   - En una tabla ancha, un nulo no dice si faltan contratos, si el año no ha terminado o si no hubo restricción electoral.
   - La F8 agrega I12 como filas nuevas, sin cambiar las columnas.
   - Costo: la columna `valor` mezcla pesos y porcentajes, así que nunca se suma. La guía de Power BI lo dice.
2. **Una entidad es su clave:** NIT y código. Dos NIT tienen varios códigos (dos y tres). Cada código compra por su cuenta y es una fila de `dim_entidad`, así que Power BI hace la misma cuenta.
3. **Mínimo: 30,** contados en la base de cada medida. Quedan 303 de 562 casillas, con el 99 % de los contratos y del valor. Sin prestación de servicios quedan 132 de 520, con el 85 %. I01 se muestra siempre, porque es un conteo.
4. **Cuatro ámbitos,** y la misma fórmula en todos: `Todos`, `Sin prestación de servicios`, `Sin extremos` y `Sin prestación de servicios ni extremos`. I04 cuenta procesos y solo usa el primero.
5. **El año es el de la firma,** y en I04 el de la publicación del proceso. `anio_completo` es verdadero cuando el año terminó diez días antes de la foto o más, por el atraso con que llegan las firmas: 2026 estará completo en la foto del 11 de enero, no en la del 4. Los 2.133 contratos sin firma no entran en ningún año: los cuenta la regla E01.
6. **Cero oferentes es un dato que falta.** Un proceso con contrato tuvo al menos uno. Los 230 salen del denominador y los cuenta una regla nueva, N19. Un solo oferente da 33,7 % (3.144 de 9.333); con ellos daría 32,9 %.
7. **I04 por entidad y año, sin partir por modalidad** *(cambia el diseño §8)*. Partido, solo 84 de 904 casillas llegan a 30 procesos, con el 44,5 % de ellos; sin partir, 119 de 382, con el 73,1 %. Por modalidad se calcula desde `ind_proceso`.
8. **Pesos constantes de diciembre de 2025,** una base fija que solo cambia con un PR.
   - Un mes sin índice usa el último publicado, y la fila lo dice: «IPC provisional».
   - La prueba `ipc_al_dia` avisa en la página de la corrida si falta un mes que el DANE ya debió publicar. No detiene nada. El DANE lo publica hacia el quinto día hábil del mes siguiente (el de diciembre, el 8 de enero), y la prueba espera diez días.
   - Lo actualizas tú, una línea al mes en `ipc.csv`. Queda en la guía de operación.
9. **Extremo es la regla Q05,** que ya existe: $100 mil millones o más, o sobre el percentil 99,9. La marca sale en `fct_contratos`, y así la lista por revisar en SECOP II se saca del archivo publicado. El percentil se mueve un poco cada semana, y la ficha lo dice.
10. **I07 separa lo que sube de lo que baja.** `n_base` y `n_total` muestran la cobertura: 166.319 de 191.548 contratos firmados. La medida da 13,0 %. La ficha da también el rango posible, entre 11,3 % y 24,5 %, según lo que haya pasado en los que no tienen valor inicial.
11. **I10 usa la restricción a la contratación directa** (2018, 2022 y 2026), que aplica a todas las entidades.
    - «Víspera» son los 30 días anteriores, sin salir del año: del 1 de enero al día antes.
    - En un año sin restricción, o incompleto, el valor es nulo y la nota lo dice. *(Al ejecutar: el numerador y el denominador también, para que ese año no entre al juntar varios.)*
12. **I11 queda solo en la ficha, con sus cifras de cobertura.** El 24 % de los contratos no tiene nada facturado, y 112 de 427 casillas de 2020 a 2025 no tienen ni una factura. Publicarlo por entidad mediría quién registra sus pagos, no quién paga.
13. **La ventana de I09 se cuenta en días calendario,** de fecha a fecha: se puede repetir a mano. Las 3 sin ventana válida quedan nulas y las cuenta otra regla, N20.
14. **El ejemplo a mano** sale de la casilla de 2025 con menos contratos que muestra todos los indicadores: 62 contratos y 47 procesos. Se escoge por ser corta, no por su resultado.
15. **Los tres hallazgos** que recomiendo, porque cubren lo que debes poder explicar:
    - la contratación directa se adelanta a enero en los años con restricción, y el semestre pesa lo mismo;
    - la directa es el 84,5 % de los contratos, pero el 18,4 % si se quita la prestación de servicios;
    - más contratos no es más plata: las mismas 25 entidades firman 65 % más y su valor real no sube. *(Cambió al ejecutar: ver la corrección en «Hechos medidos».)*
16. **Las pruebas corren en cuatro procesos** con `pytest-xdist`, en el Mac y en el CI. `uv` lo baja de PyPI y queda fijado en `uv.lock`. El límite del CI sigue en 15 minutos.
17. **Ejecución:** la hago yo en esta sesión, con TDD, porque cada tarea usa las tablas de la anterior. Codex revisa toda la rama y después la sesión principal, antes de subirla.

## Restricciones globales

- `make check` en verde antes de cada commit. Las pruebas no salen a internet ni leen `data/`.
- Commits con Conventional Commits en español y el trailer `Co-Authored-By` de Claude. Nada se sube antes de la revisión de la sesión principal, y nada va directo a `main`.
- Se habla de «alertas para revisión», nunca de corrupción. Un indicador describe: no acusa ni hace listas de peores. Los hallazgos no nombran entidades.
- Ningún registro se borra en silencio: se marca, se cuenta y se explica.
- Ningún nombre, documento, correo, sal, token ni ruta local en pruebas, documentos, mensajes o registros. Al consultar la foto real, solo conteos.
- El build con la foto real usa la sal inventada, y nada de lo que salga de él se publica.
- El `.yml` de cada modelo, con su grano, se escribe antes que su SQL. SQL en minúsculas y líneas de 100.
- Toda cifra que quede en un documento se vuelve a calcular al ejecutar. Las de este plan son para decidir.

## Foco de revisión

1. **La primera foto de enero:** 2027 con pocos contratos, 2026 recién terminado y sin IPC de diciembre ni de enero. No debe perderse ningún contrato, ninguno de los dos años debe pasar por completo, y el valor constante debe decir que es provisional → Task 5 `test_la_primera_semana_de_enero`.
2. **La primera corrida después de fusionar** se compara con un release de ocho archivos y un `fct_contratos` sin las columnas nuevas. Debe publicar los diez → Task 6 `test_despues_de_un_release_de_ocho_salen_los_diez`.
3. **Un contrato de varios billones de pesos.** El valor constante no debe desbordarse ni detener el build → Task 2 `test_un_valor_enorme_no_se_desborda`.
4. **Treinta contratos que suman cero,** como los comodatos. No debe dividir por cero ni mostrar 0 % → Task 5 `test_si_el_valor_suma_cero_no_hay_participacion`.
5. **Un mes que falta en medio del seed `ipc`.** Debe detener el build, no usar otro mes en silencio → Task 2 `test_un_hueco_en_el_ipc_detiene_el_build`.

---

### Task 1: Pruebas repartidas

**Archivos:** modificar `pyproject.toml`, `uv.lock`, `Makefile`, `tests/test_pipeline.py`.

**Interfaces — produce:** `make test` corre `uv run --locked pytest -n 4 --dist <modo>`. El CI llama a `make test`, así que no cambia.

- [ ] **Paso 1: la prueba que falla.** `test_las_pruebas_corren_en_cuatro_procesos`: la única línea de `_plan_de_make("test")` contiene `pytest -n 4`.
- [ ] **Paso 2: verla fallar:** `uv run --locked pytest tests/test_pipeline.py -k cuatro_procesos`.
- [ ] **Paso 3: agregar la dependencia** con `uv add --dev pytest-xdist` y cambiar la receta.
- [ ] **Paso 4: escoger el modo** midiendo `loadscope` y `worksteal`. Queda el más rápido que pase dos veces seguidas.
- [ ] **Paso 5: comprobar** que pasan las mismas 1.073 pruebas de antes, más la nueva, y `make check`.
- [ ] **Paso 6: commit** `ci(f7): reparte las pruebas en cuatro procesos`.

### Task 2: Pesos constantes y valor extremo

**Archivos:** crear `transform/tests/ipc_al_dia.sql`, `tests/test_indicadores.py`; modificar `transform/dbt_project.yml`, `transform/models/marts/core/fct_contratos.sql`, `_core__models.yml`, `transform/tests/fct_contratos_vuelve_a_la_fuente.sql`, `src/radar/export/parquet.py`, `src/radar/resumen.py`, `tests/test_estrella.py`, `tests/test_seeds.py`.

**Interfaces — produce:**
- variable de dbt `ipc_base: "2025-12-01"`;
- `fct_contratos.valor_contrato_constante DECIMAL(18,2)`, nulo solo si no hay una firma dentro del calendario: si falta en otro caso, `not_null` detiene el build;
- `fct_contratos.valor_extremo BOOLEAN`, igual a `q05` de `int_contratos__calidad`.

- [ ] **Paso 1: pruebas que fallan.** Ninguna depende de cuál sea el último mes del seed: trabajan sobre una copia recortada a noviembre de 2026.
  - `test_pesos_constantes`: $1.000.000 firmado en diciembre de 2018 (índice 100) queda en 1.522.700,00; en diciembre de 2025, igual;
  - `test_un_mes_sin_ipc_usa_el_ultimo`: firmado en enero de 2027, con el índice de noviembre de 2026 (161,91), queda en 940.460,75;
  - `test_un_valor_enorme_no_se_desborda`: 3.141.592.653.589,79 pesos no detienen el build;
  - `test_sin_firma_no_hay_valor_constante`: nulo, y `valor_extremo` nunca es nulo;
  - `test_avisa_si_el_ipc_se_atrasa`: las fotos del 22-dic y del 4-ene pasan, y la del 11-ene da `warn`;
  - `test_un_hueco_en_el_ipc_detiene_el_build`: sin un mes del medio, falla `not_null` en `valor_contrato_constante`;
  - `test_ipc_da_las_variaciones_que_publica_el_dane`: exige meses seguidos desde enero de 2015, y ya no un número fijo;
  - ampliar `test_fct_contratos_tiene_sus_columnas_y_tipos`; `test_la_conciliacion_mira_cada_columna` ya exige que la conciliación vea las dos.
- [ ] **Paso 2: implementar.** El índice del contrato es el de `least(mes de la firma, último mes del seed)`. La cuenta se hace en `DOUBLE` y se redondea a centavos. `ipc_al_dia` espera el mes anterior al de `fecha_extraccion - 10 días`.
- [ ] **Paso 3: la ayuda** de `ipc_al_dia` en `AYUDAS`: qué línea agregar y dónde.
- [ ] **Paso 4: `make check` y el build con la foto real.** Ningún contrato firmado queda sin valor constante, y hay 191 extremos.
- [ ] **Paso 5: commit** `feat(f7): valor en pesos constantes y marca de valor extremo`.

### Task 3: `ind_proceso` (I09 y la base de I04)

**Archivos:** crear `transform/models/marts/indicadores/_indicadores__models.yml`, `ind_proceso.sql`; modificar `transform/seeds/reglas_calidad.csv`, `transform/models/marts/dq_resultados.sql`, `docs/calidad_datos.md`, `tests/muestra_sintetica.py`, `tests/test_calidad.py`, `tests/test_indicadores.py`.

**Interfaces — produce `ind_proceso`:** `id_del_proceso VARCHAR`, `url_proceso VARCHAR`, `entidad_key VARCHAR`, `modalidad_key VARCHAR`, `fecha_publicacion_key INTEGER`, `fecha_publicacion DATE`, `fecha_cierre_ofertas DATE`, `ventana_dias INTEGER`, `n_oferentes INTEGER`. Dos reglas nuevas, que se miden sobre los procesos de esta tabla: N19 (cero oferentes, tope 5 %) y N20 (sin una ventana de ofertas válida, tope 1 %).

- [ ] **Paso 1: pruebas que fallan:**
  - `test_un_proceso_con_varios_contratos_cuenta_una_vez`;
  - `test_solo_entran_procesos_competitivos_con_contrato`: ni los directos ni otra fase del mismo portafolio;
  - `test_ventana_de_ofertas`: del 20-feb a las 17:00 al 25-feb a las 9:00 son 5 días; el mismo día, 0; sin cierre, o si cierra antes de publicarse, nulo;
  - `test_cero_oferentes_es_un_dato_que_falta`: nulo en `ind_proceso`, y N19 lo cuenta;
  - `CONTEOS_DE_LA_MUESTRA`, con un caso de N19 y uno de N20.
- [ ] **Paso 2: implementar.** Una fila por `id_del_proceso` de `int_contratos__proceso`. La modalidad es la del proceso, y la entidad, la de su contrato con menor `id_contrato`.
- [ ] **Paso 3: `make check` y la foto real:** 9.563 filas, 230 sin oferentes y 3 sin ventana. **Commit** `feat(f7): ventana de ofertas y oferentes por proceso`.

### Task 4: Ámbitos y participaciones

**Archivos:** crear `transform/models/intermediate/int_contratos__ambito.sql`, `int_proveedores__participacion.sql`, `transform/tests/participaciones_suman_uno.sql`; modificar `_intermediate__models.yml`, `tests/test_indicadores.py`.

**Interfaces — produce:**
- `int_contratos__ambito`: `id_contrato`, `ambito`, `entidad_key`, `anio`, `mes`, `fecha_firma`, `proveedor_key`, `grupo_modalidad`, `valor` (cero si es negativo), `valor_constante`, `valor_inicial_estimado`, `valor_adicionado`, `plazo_inicial_dias`, `dias_adicionados`;
- `int_proveedores__participacion`: `entidad_key`, `anio`, `ambito`, `proveedor_key`, `valor`, `participacion DOUBLE`, `puesto INTEGER` (1 es el mayor; un empate lo decide la clave).

- [ ] **Paso 1: pruebas que fallan:**
  - `test_a_que_ambitos_pertenece_un_contrato`: uno de servicios corriente está en `Todos` y `Sin extremos`; una obra extrema, en `Todos` y `Sin prestación de servicios`; uno sin firma, en ninguno;
  - `test_las_participaciones_suman_uno`: proveedores con 40, 30, 20 y 10 millones dan 0,4, 0,3, 0,2 y 0,1;
  - `test_las_pruebas_de_los_indicadores_detectan_el_dano[participación]`: cambiar una hace fallar `participaciones_suman_uno`.
- [ ] **Paso 2: implementar, comprobar y commit** `feat(f7): ámbitos y participación de cada proveedor`.

### Task 5: `ind_entidad_anual` (I01 a I08 e I10)

**Archivos:** crear `transform/models/marts/indicadores/ind_entidad_anual.sql`, `transform/tests/ind_entidad_anual_grano_unico.sql`, `ind_entidad_anual_cuadra.sql`, `ind_entidad_anual_se_explica.sql`; modificar `_indicadores__models.yml`, `transform/dbt_project.yml`, `tests/test_indicadores.py`.

**Interfaces — produce:**
- variable de dbt `minimo_para_indicador: 30`;
- `ind_entidad_anual`: `entidad_key VARCHAR`, `anio INTEGER`, `fecha_anio_key INTEGER` (el 1 de enero, para unirla a `dim_fecha`), `anio_completo BOOLEAN`, `ambito VARCHAR`, `indicador VARCHAR`, `medida VARCHAR`, `unidad VARCHAR`, `numerador DECIMAL(18,2)`, `denominador DECIMAL(18,2)`, `valor DOUBLE` (seis decimales; el HHI, dos), `n_base INTEGER`, `n_total INTEGER`, `nota VARCHAR`;
- solo traen numerador las medidas que se pueden juntar: I05 e I06 lo dejan nulo. Para juntar entidades o años se suman numeradores y denominadores, nunca `valor`;
- notas posibles, en orden de prioridad: `Año sin restricción`, `Año incompleto`, `Menos de 30 contratos` o `Menos de 30 procesos`, `El denominador es cero`, `IPC provisional` (la única que acompaña a un valor).

- [ ] **Paso 1: la muestra a mano.** Una entidad con 30 contratos de 2025 por $100 millones y cuatro proveedores con el 40, 30, 20 y 10 %. Los diez contratos del mayor son directos.
- [ ] **Paso 2: pruebas que fallan:**
  - `test_hhi_y_mayores_proveedores`: 3.000 puntos, 0,4 y 1,0;
  - `test_directa_en_numero_y_en_valor`: 0,333333 y 0,4;
  - `test_un_solo_proveedor_da_diez_mil`, y `test_el_hhi_es_el_de_la_medida_dax`: la suma de cuadrados de §13, hecha sobre `fct_contratos`, da lo mismo;
  - `test_con_29_no_se_muestra_y_se_explica`: `valor` nulo, `n_base` 29, nota y numerador presentes; con 30, sí;
  - `test_lo_que_sube_no_se_compensa_con_lo_que_baja`: uno sube un millón y otro baja uno; las dos razones son positivas e iguales;
  - `test_el_contrato_sin_valor_inicial_baja_la_cobertura`: `n_base` 30 y `n_total` 31;
  - `test_diciembre_y_la_vispera`: 2022 cuenta del 1 al 28 de enero; 2025 dice `Año sin restricción`; 2026, `Año incompleto`;
  - `test_la_primera_semana_de_enero`: en la foto del 4-ene-2027 ni 2026 ni 2027 están completos, sus contratos están y `valor_constante` dice `IPC provisional`; en la del 11-ene, 2026 sí;
  - `test_si_el_valor_suma_cero_no_hay_participacion`: nulo y `El denominador es cero`;
  - `test_las_pruebas_de_los_indicadores_detectan_el_dano`: una fila repetida, un contrato de menos, una participación de 1,2, un HHI de 10.001 y un nulo sin nota hacen fallar, cada uno, su prueba de dbt.
- [ ] **Paso 3: implementar.** Una consulta agrega por entidad, año y ámbito; otra pasa cada medida a su fila; una sola expresión decide `valor` y `nota`, para que la regla del mínimo esté en un solo sitio.
- [ ] **Paso 4: pruebas de dbt:** participación entre 0 y 1; razón, 0 o más; HHI entre 0 y 10.000; `valor` nulo si y solo si la nota lo explica; cada clave está en su dimensión; en `Todos`, los contratos y el valor suman lo mismo que los firmados de `fct_contratos`.
- [ ] **Paso 5: `make check`, la foto real y commit** `feat(f7): indicadores por entidad y año`.

### Task 6: Exportación y publicación

**Archivos:** modificar `src/radar/export/parquet.py`, `tests/test_exportacion.py`, `tests/test_publicacion.py`, `tests/test_novedades.py`, `tests/test_flujos.py`.

**Interfaces — produce:** `EXPORTABLES` con diez tablas; `FORMAS` con las listas cerradas de `ambito`, `indicador`, `medida`, `unidad` y `nota`, y `id_del_proceso: CO1[.]REQ[.][0-9]+`.

- [ ] **Paso 1: pruebas que fallan:**
  - la lista de `test_salen_el_mensual_y_las_siete_tablas_de_la_estrella`, con las dos nuevas y otro nombre;
  - `test_un_texto_fuera_de_su_lista_no_sale[ambito|medida|nota|id_del_proceso]`: el nombre de un proveedor en esas columnas detiene la exportación;
  - `test_despues_de_un_release_de_ocho_salen_los_diez`: el anterior no trae las `ind_*`; se compara, se publican diez y `latest` lleva a ellos;
  - `test_el_respaldo_de_esa_semana_trae_las_tablas_nuevas`: si el release de la semana tiene ocho, `hace_falta` dice que sí, y la foto siguiente publica diez;
  - `test_una_columna_nueva_no_cambia_las_novedades`: un `fct_contratos` sin las dos columnas se compara igual.
- [ ] **Paso 2: implementar.** `release.py` no debería cambiar: `ARCHIVOS` sale de `EXPORTABLES`, y para comparar bastan los dos `fct_*`.
- [ ] **Paso 3: exportar la foto real a una carpeta temporal,** pasar la guarda de datos personales y borrar la carpeta.
- [ ] **Paso 4: `make check` y commit** `feat(f7): publica los indicadores`.

### Task 7: Las fichas

**Archivos:** crear `docs/indicadores.md`; modificar `docs/propuesta_de_valor.md`, `powerbi/README.md`, `tests/test_indicadores.py`.

- [ ] **Paso 1: la prueba que falla.** `test_cada_medida_tiene_su_ficha`: las medidas del modelo, las de `FORMAS` y las del documento son las mismas.
- [ ] **Paso 2: escribir las fichas** I01 a I11: definición, fórmula, sobre cuántos contratos, cómo se lee, límites y ejemplo. I12 dice que es de la F8. Los límites que no pueden faltar:
  - I01: entrar a SECOP II no es contratar más, y la lista de los extremos;
  - I02: por qué se separa la prestación de servicios;
  - I04 e I09: solo se ven los procesos que terminaron en contrato, sin los desiertos;
  - I05 e I06: los consorcios (705, el 18 % del valor) cuentan como otro proveedor; no se suman ni se promedian; la medida DAX de §13 no aplica el mínimo;
  - I07: el rango posible y por qué los que faltan no son cualquiera;
  - I11: la cobertura por año y por qué no se publica.
- [ ] **Paso 3: comprobar cada ejemplo desde el Parquet crudo,** con una consulta aparte que no usa el SQL del proyecto. La consulta queda en el documento para que la repitas.
- [ ] **Paso 4: las cifras con †** de `propuesta_de_valor.md`, recalculadas y con la fecha de la foto.
- [ ] **Paso 5: `powerbi/README.md`:** cómo se relacionan las dos tablas, que `valor` va en «No resumir» y una medida para leer un indicador. Digo que no está probada en Power BI.
- [ ] **Paso 6: commit** `docs(f7): ficha de cada indicador, con su ejemplo`.

### Task 8: Tres hallazgos preliminares

**Archivos:** crear `docs/hallazgos_preliminares.md`.

- [ ] **Paso 1: calcular cada uno por dos caminos:** desde los indicadores y desde el Parquet crudo.
- [ ] **Paso 2: escribirlos** con la misma forma: qué se ve, cómo se comprobó, qué explicación legítima tiene y qué no dice. Son agregados, sin nombrar entidades. El encabezado lleva el aviso del diseño §11.
- [ ] **Paso 3: commit** `docs(f7): tres hallazgos preliminares`.

### Task 9: Documentos al día

**Archivos:** modificar `README.md`, `docs/diseno_tecnico.md` (§7, §8, §10, §12 y §13), `docs/plan_de_trabajo.md`, `docs/operacion.md`, `docs/decisiones/ADR-006-publicacion-semanal.md`, `data/README.md`, `docs/bitacora.md`.

- [ ] **Paso 1:** donde dice «ocho» archivos, escribir «todos los Parquet» o el número nuevo.
- [ ] **Paso 2:** en la guía de operación, una fila mensual: agregar el IPC, quién, dónde y qué pasa si se olvida.
- [ ] **Paso 3:** en el diseño y el plan de trabajo, los cambios de las decisiones 1, 7, 11, 12 y 13.
- [ ] **Paso 4:** bitácora, sin «Con mis palabras». **Commit** `docs(f7): diseño, operación y bitácora`.

### Task 10: Revisión

- [ ] **Paso 1:** Codex revisa toda la rama (`exec -s read-only`). Cada hallazgo se comprueba antes de corregirlo.
- [ ] **Paso 2:** comprobar que cada prueba nueva falla sin su corrección, quitándolas una a una en una copia.
- [ ] **Paso 3:** `make check` y el build con la foto real. Mandar el commit final a la sesión principal y esperar su revisión.

### Task 11: Tu explicación y la publicación

- [ ] **Paso 1:** las cuatro preguntas de «Debes poder explicar» y la de entrevista. Tus respuestas van a la bitácora tal como las escribas, y te explico lo que no esté bien.
- [ ] **Paso 2:** cuando la F6 esté en `main`: `git fetch` y `git rebase --onto origin/main <último commit de la F6 que tenga esta rama>`.
- [ ] **Paso 3:** subir la rama, abrir el PR con el milestone «F7 · Indicadores» y anotar cuánto tarda ahora el CI. Pedirte permiso para ensayar el flujo semanal desde la rama con `hasta=comparar`, que no publica nada.
- [ ] **Paso 4:** con el CI en verde y tu visto bueno, fusionar con *squash* y el correo noreply, y comprobar el autor en `main`. **Recomiendo esperar a que salgan bien las corridas del 28 y del 29 de diciembre:** así no cambia lo que prueban, y las tablas nuevas salen el 4 de enero.

**Opcional, cuando quieras:** abrir en SECOP II los 8 contratos extremos sin respaldo en su proceso. Te paso los enlaces por aquí, y en el documento solo queda cuántos se confirmaron.

## Qué cambió al ejecutarlo

El plan quedó como lo aprobaste. Esto es lo que se hizo distinto, y por qué:

- **El tercer hallazgo es otro.** El aumento de las 25 entidades es de una sola. Las otras 24, juntas, firman lo mismo.
- **Los años que I10 no puede medir no traen totales.** Con ellos, juntar varios años bajaba la víspera de 45,4 % a 15,9 %.
- **Los contratos que no dicen su proveedor no entran en I05 ni I06.** Juntos parecían uno solo. `n_base` dice cuántos entraron.
- **Una modalidad nueva también detiene el build si solo aparece en un proceso,** cuando ese proceso ya tiene un contrato firmado. Antes, sus procesos desaparecían de I04 con un simple aviso.
- **La guarda de la exportación es más estricta.** Donde va un código solo cabe ese código, y la etiqueta de un proveedor protegido tiene que salir de su clave.
- **La conciliación mira cada entidad, año, ámbito y medida.** Antes sumaba todas las entidades, y dos errores que se compensaran no se notaban.
- **Un aviso que pide hacer algo sale a la vista en la página de la corrida.** Antes todos quedaban plegados, y el del IPC habría pasado inadvertido.
- **Los dos intermedios están en `marts/indicadores/`,** porque leen `fct_contratos` y ningún intermedio lee un mart.
- **La ficha del HHI no dice «baja», «moderada» ni «alta».** Esos cortes son de la guía de fusiones de Estados Unidos, que los cambió en 2023. En su lugar da la mediana del Atlántico.
- **No conviene fusionar un lunes.** Si entra después del release de ese día, le faltarían los dos archivos nuevos, y el respaldo lo daría por incompleto. No basta con evitar unas horas: GitHub atrasa las corridas.
- **La revisión de Codex encontró 28 problemas distintos** en toda la rama. Se corrigieron 18, y los otros 10 están en el PR con su motivo. En la foto real, ninguno cambiaba un valor de los que se muestran.
- **La segunda revisión, de otra sesión de Claude, dañó el código 113 veces** y encontró 15 daños que ninguna prueba notaba. Con cuatro cambiaban cifras publicadas. Doce ya tienen prueba, y los otros tres no cambian ninguna cifra.
