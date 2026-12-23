# F5 · Modelo en estrella — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** que los datos limpios queden en un modelo en estrella, con el grano escrito, las personas protegidas y cada número rastreable hasta la fuente.

**Arquitectura:** entre el staging y la publicación aparecen dos capas:
1. **Intermedios:** quién es el proveedor y si su nombre se puede mostrar (`int_contratos__proveedor`), qué versiones de un contrato valen y en qué orden (`int_modificaciones__publicadas`), y cuánto valía y duraba al firmarse (`int_contratos__inicial`).
2. **Estrella** (`marts/core/`): cinco dimensiones y dos tablas de hechos.

`make export` publica la estrella completa o no publica nada, y antes comprueba que ningún archivo traiga el nombre ni el documento de una persona protegida.

**Stack:** el de la F4, sin dependencias nuevas.

**Spec:** [plan de trabajo §5 F5](../plan_de_trabajo.md#f5--modelo-en-estrella-semana-5--v030) y [diseño técnico](../diseno_tecnico.md) (§7 modelo, §10 pruebas, §11 privacidad, §13 Power BI).

## El grano de cada tabla

| Tabla | Una fila es… | Clave | Filas hoy |
|---|---|---|---|
| `fct_contratos` | un contrato, también si no se ha firmado | `id_contrato` | 193.681 |
| `fct_modificaciones` | una modificación publicada de un contrato | `identificador_modificacion` | 136.305 |
| `dim_entidad` | una entidad compradora: su NIT y su código | `entidad_key` | 148 + 1 |
| `dim_proveedor` | un proveedor: un documento o, si no trae uno válido, un código | `proveedor_key` | 51.454 + 1 |
| `dim_fecha` | un día, de 2015 a 2027 | `fecha_key` (`20261222`) | 4.748 + 2 |
| `dim_modalidad` | una modalidad tal como aparece, con su grupo | `modalidad_key` | 13 + 1 |
| `dim_categoria` | una clase UNSPSC, con su familia y su grupo | `categoria_key` | 1.091 + 1 |

El «+ 1» es la fila `-1 / Sin información`. En `dim_fecha` hay otra más: `-2 / Fuera del calendario`.

## Hechos medidos al planear (foto del 22-dic-2026)

**Proveedores**
- Son 51.750 códigos y 51.239 documentos. 293 documentos tienen más de un código, y 65 aparecen con más de un tipo (283 contratos), casi siempre cédula y NIT.
- 238 contratos no traen un documento válido. Otros 9 traen uno de relleno, como `999999999`, que juntaría a proveedores distintos.
- El registro no basta para saber quién es una persona: en 23.382 contratos dice otra cosa, pero el documento no es un NIT.
- `referencia_del_contrato` trae 9 valores que son el nombre o el documento de una persona. Es texto libre: no se publica.

**Valor y plazo al firmar**
- **`dias_adicionados` de la fuente no es el total:** solo trae los días de la última modificación. Las versiones muestran que el fin se corrió en 34.801 contratos; en 13.968 de ellos la fuente da otra cifra, y en 10.126 dice cero.
- En los contratos sin ningún cambio, donde el valor inicial se conoce, el valor adjudicado acierta en el 99 % y el precio base en el 98 %. Solo sirven si el proceso tiene un único contrato.
- Si a una adición todavía no le llega su detalle (N08), el valor del contrato ya suele traer el cambio: en 1.080 casos comparables, 721 ya subieron.

**Fechas y dimensiones**
- Sin firma, 2.133 contratos; sin inicio, 4.008; sin fin, 1. Terminan después de 2027, 289, y uno empieza en 2007.
- Sin clase UNSPSC, 294, y 6 con una clase sin nombre. Sin modalidad, 23.
- Las 148 entidades tienen un solo nombre, ciudad, orden, sector y rama.

**La sal** (probado en una copia temporal, con datos inventados)
- Una variable de sesión de DuckDB, puesta por un *plugin* de dbt-duckdb, no deja rastro: la sal no aparece en `target/`, los registros, la base ni la documentación.
- Con `error()` dentro del SQL, dbt terminó «bien» sin sal y con todas las claves vacías: DuckDB descarta el error al simplificar. Por eso la sal se exige antes de empezar, en Python.
- Una etiqueta de seis caracteres, como la del diseño, se repite 63 veces. Con diez, ninguna.

## Decisiones de este plan (para tu revisión)

1. **Un solo PR, no dos** *(cambia el plan de trabajo)*. La integridad y la conciliación necesitan hechos y dimensiones juntos. Rama `feat/f5-modelo-en-estrella`, con un commit por tarea.
2. **Quién muestra su nombre** *(cambia el diseño §11; se ajustó al ejecutar, ver abajo)*. Solo si se cumplen las tres condiciones en **todos** los contratos del proveedor:
   - su tipo de empresa está en una lista de 23 tipos permitidos;
   - su documento es un NIT de empresa: nueve dígitos que empiezan por 8 o 9;
   - no es un consorcio ni una unión temporal, que suelen llevar nombres de personas.

   Todo lo demás se protege, también «Otro», «Empresa unipersonal», quien no está en el registro y un tipo nuevo.
   - **Resultado:** 4.110 proveedores muestran su nombre. Tienen el 10 % de los contratos y el 48 % del valor.
   - **Costo:** 1.091 proveedores con NIT de empresa quedan sin nombre (3.733 contratos, 35 % del valor). Conservan su clave, así que la concentración se calcula igual. Recomiendo empezar así: mostrar un nombre después es fácil; retirarlo, imposible.
3. **Un proveedor, una clave** *(cambia el diseño §11)*. `proveedor_key` son los primeros 32 caracteres de `sha256(sal + documento)`, sin el tipo: así quien aparece con cédula y con NIT no queda dos veces. Sin documento válido, se usa el código. La etiqueta pública es el tipo y diez caracteres de la clave: «Persona natural · 3F9A1C2B7D» o «Sin clasificar · …», para no afirmar que alguien es persona natural cuando hay duda.
4. **La sal** tiene 32 caracteres o más. Sin ella dbt no construye nada y dice qué hacer. `make build` y `make frescura` la leen de `.env`; las pruebas y el CI usan una inventada, sin *secret*.
5. **Claves.** Las dimensiones llevan una clave sustituta: un hash de la clave natural, que no cambia de un build a otro. Los hechos no la necesitan: `id_contrato` ya es única, estable y pública *(quita `contrato_key` del diseño §7)*.
6. **El calendario se queda en 2015–2027.** Los 290 contratos con una fecha por fuera van a la fila `-2` y conservan su fecha real en el hecho. Ampliarlo hasta 2056 pediría festivos que nadie conoce. Si pasan del 1 %, el build se detiene: es la señal para ampliarlo. Power BI no admite nulos ni huecos en una tabla de fechas, así que la guía de carga quita las filas `-1` y `-2`; esos contratos salen allá como «(En blanco)».
7. **Valor inicial** *(se ajustó al ejecutar, ver abajo)*. Cada contrato dice con qué método se obtuvo:

   | `metodo_valor_inicial` | Cuándo | Contratos |
   |---|---|---|
   | `sin cambios` | Sin versiones publicadas, sin días adicionados y sin adiciones pendientes: es el valor actual | 100.603 |
   | `adjudicado` | El proceso tiene un solo contrato y valor adjudicado | 7.062 |
   | `precio base` | El proceso tiene un solo contrato y no trae valor adjudicado | 53.087 |
   | nulo | No se puede estimar; casi siempre porque el proceso tiene varios contratos | 32.929 (17 %) |

   Descarté una cuarta vía, comparar la suma de los contratos con el precio base del proceso: suma 9.683 contratos, pero solo 401 cambiaron después, y complica la explicación.
8. **Plazo inicial y días adicionados** *(precisa R02 e I08; se ajustó al ejecutar, ver abajo)*. El fin inicial es el de la primera versión publicada menos los días que esa versión agregó. `dias_adicionados` pasa a ser fin actual menos fin inicial, igual que `valor_adicionado` es valor actual menos valor inicial. Se puede estimar en 185.992 contratos (96 %); en el resto queda nulo.
9. **Modificaciones.** Solo entran las publicadas. Las 22.117 restantes las cuenta una regla nueva, E02. Que `identificador_modificacion` no se repita ya se prueba en el staging desde la F4; se agrega la misma prueba al hecho. Las 2 publicadas con un valor imposible (N09) quedan con el valor nulo y marcadas.
10. **Intermedios** *(cambia el plan de trabajo)*. `int_procesos_por_contrato` no se crea: `int_contratos__proceso`, de la F4, ya hace el cruce. `int_modificaciones_por_contrato` se parte en dos, porque versiones y estimación son preguntas distintas. Suspensiones y cesiones se cuentan con la columna `tipo` de `fct_modificaciones`.
11. **Historial:** todas las dimensiones son tipo 1. Si un proveedor o una entidad cambia de nombre, queda el del contrato más reciente. Una prueba avisa cuando una entidad cambia.
12. **La documentación de dbt** sale en una sola página, `data/docs/index.html`, que no se versiona. Se publica en la F6.
13. **Ejecución:** la hago yo en esta sesión, con TDD, porque cada tarea usa las tablas de la anterior. Codex revisa toda la rama y después la sesión principal, antes de subirla.

**Lo que cambió después de aprobar el plan.** Una segunda revisión propuso tres ajustes, y la de Codex encontró otros. Los comprobé con la foto completa. Las cifras de arriba son las del plan aprobado; estas son las que quedan:

- **Nombres (2):** el nombre también cuenta. Se protege el que dice «consorcio» o «unión temporal», trae un correo o un número largo, parece el de una persona, es igual al de alguien protegido o lleva dentro su nombre completo. Muestran su nombre 4.059 proveedores, 51 menos.
- **Valor inicial (7):** sin estimar quedan 25.229 contratos (13 %).
  - Hay un método más, «primera versión» (24.756 contratos). Si la primera modificación suspende, reactiva o concluye el contrato, el valor de esa versión es el de la firma: de 21.414 versiones posteriores de esos tipos, solo una lo cambió.
  - Un precio a diez veces o más de lo que valía el contrato no se usa. Son 72 y los cuenta una regla nueva, N18. Con ellos aparecían 2,85 billones de pesos en reducciones que no son creíbles.
- **Plazo inicial (8):** solo se restan los días de una modificación general. Las demás también traen días a veces, pero de 1.555 versiones posteriores solo 3 movieron el fin. Cambian 345 contratos, y el plazo se conoce en 186.014 (96 %).
- **Primera versión (7 y 8):** no sirve si antes se registró una adición de la que falta el detalle, porque ya puede traer ese otro cambio. Pasa en 44 contratos. Lo encontré al revisar la rama. Por lo mismo, 59 versiones quedan sin `cambio_valor`.
- **Oferentes:** `n_oferentes` cuenta proveedores distintos y no respuestas. Cambia en 122 contratos.
- **Entidades:** cada dato es el último que se conoce, no el del último contrato. Hoy da lo mismo.

## Qué se publica (lo autorizas al aprobar)

- **La rama y su PR** hacia `main`, con el milestone «F5 · Modelo en estrella». Con tu explicación y el CI en verde, se fusiona con *squash* y el correo noreply.
- **El release v0.3.0**, como *latest*, con ocho Parquet (unos 20 MB): el mensual de siempre, con las mismas columnas y tipos, y las siete tablas de la estrella.
  - Los archivos no traen nombres ni documentos de personas, pero **un seudónimo no es anónimo**: con `id_contrato` o el enlace, cualquiera ve el nombre en SECOP II, que es público. Lo que se evita es que nuestros archivos sirvan para buscar a alguien por su nombre. El ADR-005 lo dice así.
  - Publicar no se puede deshacer. Si prefieres esperar, la v0.3.0 puede llevar solo el mensual, y la estrella saldría con el tablero de la F9.
- **Milestones en GitHub:** cerrar F0 a F4, que ya terminaron y siguen abiertos, y F5 al publicar la v0.3.0.

No se descarga nada ni se vuelve a bajar la foto.

**Qué necesito de ti:** crear la sal en la Task 8, con los pasos que te daré, y responder las preguntas de la Task 10.

## Restricciones globales

- `make check` en verde antes de cada commit. Las pruebas no salen a internet ni leen `data/`.
- Commits con Conventional Commits en español y el trailer `Co-Authored-By` de Claude. Nada se sube antes de la revisión de la sesión principal.
- Ningún registro se borra en silencio: se marca, se cuenta y se explica. Lo que no se puede estimar queda nulo, nunca inventado.
- Ningún nombre, documento, correo, sal, token ni ruta local en pruebas, documentos, mensajes o registros. Al consultar la foto real, solo conteos.
- Se habla de «alertas para revisión», nunca de corrupción.
- El `.yml` de cada modelo, con su grano, se escribe antes que su SQL. SQL en minúsculas y líneas de 100.
- `mart_contratos_mensual` no cambia. `fct_alertas`, `dim_regla`, `puntaje_alerta` y `prioridad` son de la F8.

## Foco de revisión

1. **La sal falta, está vacía o es muy corta.** Debe detenerse antes de crear una tabla y decir qué hacer → Task 1 `test_sin_sal_dbt_no_empieza`.
2. **Una empresa con un contrato limpio y otro con datos contradictorios.** No debe quedar con el nombre en uno y protegida en el otro → Task 2 `test_una_duda_protege_todos_los_contratos_del_proveedor`.
3. **Llega un tipo de empresa que nadie ha clasificado.** Debe quedar protegido y avisar → Task 2 `test_un_tipo_de_empresa_nuevo_queda_protegido_y_avisa`.
4. **La exportación falla a la mitad.** No debe quedar una mezcla de archivos viejos y nuevos, con claves que no cruzan → Task 6 `test_si_una_tabla_falla_no_cambia_ningun_archivo`.
5. **Un contrato con una fecha imposible,** como 2206. No debe perderse ni quedar como si no tuviera fecha → Task 5 `test_una_fecha_fuera_del_calendario_se_cuenta_y_se_conserva`.

---

### Task 1: La sal

**Archivos:** crear `src/radar/sal.py`, `transform/macros/claves.sql`, `tests/test_sal.py`; modificar `transform/profiles.yml`, `Makefile`, `.env.example`, `tests/conftest.py`, `tests/test_pipeline.py`.

**Interfaces — produce:**
- `radar.sal.Plugin`, un *plugin* de dbt-duckdb que pone la variable de sesión `sal_seudonimos` en cada cursor; `radar.sal.leer_sal(entorno: Mapping[str, str]) -> str`, que falla si faltan 32 caracteres;
- macros `seudonimo(texto)`: `left(sha256(sal || texto), 32)`; y `clave(columnas)`: `md5` de las columnas unidas con `|`, o `'-1'` si alguna es nula;
- `SAL_INVENTADA` en `tests/muestra_sintetica.py`, para las pruebas y `make build-sintetico`. Es una frase con espacios, que el hook de secretos no confunde con una sal real.

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_sin_sal_dbt_no_empieza[falta|vacía|espacios|corta]`: termina con error, el mensaje nombra `SAL_SEUDONIMOS` y `.env.example`, no repite el valor y la base no tiene tablas;
  - `test_la_sal_no_queda_escrita`: después de `dbt build` y `dbt docs generate`, no aparece en ningún archivo de `target/`, los registros ni la base, ni en ninguna celda de texto de ninguna tabla;
  - `test_la_clave_depende_de_la_sal`: igual con la misma sal, distinta con otra, e igual a `hashlib.sha256` calculado en Python;
  - `test_make_build_y_frescura_leen_env`; `test_build_sintetico_no_lee_env`.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_sal.py tests/test_pipeline.py`.
- [ ] **Paso 3: implementar.** El error es un `DbtRuntimeError`, que dbt muestra en tres líneas y sin traza.
- [ ] **Paso 4: verificar.** `make check`. **Commit** `feat(privacidad): la sal llega a DuckDB sin quedar escrita`.

### Task 2: Quién es el proveedor y si se muestra (ADR-005)

**Archivos:** crear `transform/seeds/mapa_tipos_empresa.csv`, `int_contratos__proveedor.sql`, `marts/core/dim_proveedor.sql`, `marts/core/_core__models.yml`, `docs/decisiones/ADR-005-seudonimos-para-las-personas.md`, `tests/test_estrella.py`; modificar la macro `documento`, los `.yml`, `tests/muestra_sintetica.py`, `tests/test_seeds.py`, `tests/test_staging.py`.

**Interfaces — produce:**
- `mapa_tipos_empresa`: `tipo_empresa, tipo_proveedor, muestra_nombre`, con los 31 tipos que trae el registro;
- `int_contratos__proveedor`, una fila por contrato: `id_contrato, proveedor_key, tipo_proveedor, protegido, documento, nombre`. No sale del warehouse;
- `dim_proveedor`: `proveedor_key, proveedor_nombre_publico, tipo_proveedor, protegido`. `tipo_proveedor` es `Persona jurídica`, `Persona natural`, `Consorcio o unión temporal`, `Sin clasificar` o `Sin información`;
- `documento()` deja nulo un documento de relleno: menos de cinco caracteres, o el mismo dígito repetido. Q06 pasa de 238 a 247 contratos.

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_quien_muestra_su_nombre`: una S.A.S. con NIT `900000001` lo muestra. No lo muestran: la misma con cédula, un «NIT» de diez dígitos que empieza por 1, «Otro», «Empresa unipersonal», un consorcio y quien no está en el registro;
  - `test_una_duda_protege_todos_los_contratos_del_proveedor`;
  - `test_un_tipo_de_empresa_nuevo_queda_protegido_y_avisa`;
  - `test_un_documento_es_un_proveedor`: con dos códigos y dos tipos, una clave; dos códigos con `999999999`, dos claves;
  - `test_la_etiqueta_protegida_no_se_repite_ni_trae_datos`: es `tipo_proveedor`, ` · ` y diez caracteres de la clave;
  - `test_queda_el_nombre_del_contrato_mas_reciente`.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar,** primero el `.yml`.
- [ ] **Paso 4: escribir el ADR-005:** contexto con cifras, opciones (no publicar proveedores, mirar solo el registro, regla estricta), decisión, por qué un seudónimo no es anónimo, y cómo se guarda la sal y qué pasa si se pierde.
- [ ] **Paso 5: verificar.** `make check`. **Commit** `feat(dbt): dim_proveedor con las personas protegidas (ADR-005)`.

### Task 3: Dimensiones de entidad, modalidad, categoría y fecha

**Archivos:** crear `marts/core/dim_{entidad,modalidad,categoria,fecha}.sql`, `transform/tests/{entidades_sin_cambios,dim_fecha_sin_huecos}.sql`; modificar `_core__models.yml`, `transform/macros/claves.sql`, `tests/test_estrella.py`.

**Interfaces — produce:**
- `dim_entidad`: `entidad_key, nit_entidad, codigo_entidad, nombre_entidad, departamento, ciudad, orden, sector, rama`;
- `dim_modalidad`: `modalidad_key, modalidad, grupo_modalidad`;
- `dim_categoria`: `categoria_key, clase, nombre_clase, familia, nombre_familia, grupo, nombre_grupo`;
- `dim_fecha`: `fecha_key INTEGER, fecha DATE, anio, trimestre, mes, nombre_mes, dia_semana, nombre_dia, es_festivo, nombre_festivo, es_dia_habil, es_cierre_vigencia` (diciembre), `ley_garantias_directa, ley_garantias_convenios`;
- macro `fecha_key(fecha)`: `aaaammdd`, `-1` si es nula y `-2` si cae fuera de 2015–2027.

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_cada_dimension_tiene_su_fila_sin_informacion`: una sola, con clave `-1`;
  - `test_el_calendario`: 4.748 días seguidos, 234 festivos; el 21-jun-2026 está en Ley de Garantías y el 22 no; un sábado y un festivo no son hábiles;
  - `test_una_clase_sin_nombre_conserva_su_familia`;
  - `test_una_entidad_que_cambia_avisa_y_deja_el_dato_mas_reciente`.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check`. **Commit** `feat(dbt): dimensiones de entidad, modalidad, categoría y fecha`.

### Task 4: Versiones, valor y plazo iniciales

**Archivos:** crear `int_modificaciones__publicadas.sql`, `int_contratos__inicial.sql`, `marts/core/fct_modificaciones.sql`; modificar los `.yml`, `tests/muestra_sintetica.py`, `tests/test_estrella.py`.

**Interfaces — produce:**
- `int_modificaciones__publicadas`: las modificaciones publicadas con `orden` (1, 2, …) por `fecha_de_aprobacion` dentro del contrato;
- `int_contratos__inicial`: `id_contrato, valor_inicial_estimado, metodo_valor_inicial, valor_adicionado, plazo_inicial_dias, metodo_plazo_inicial, dias_adicionados, n_modificaciones`. `metodo_plazo_inicial` es `sin cambios`, `primera versión` o nulo;
- `fct_modificaciones`: `identificador_modificacion, id_contrato, fecha_aprobacion_key, fecha_aprobacion, orden, tipo, valor_version, valor_anterior, cambio_valor, valor_imposible, dias_extendidos, fecha_fin_version`. Los valores son `DECIMAL(18,2)`. El valor anterior de la primera versión es el inicial estimado.

Una adición está **pendiente** si no tiene su detalle (N08) y su tipo no es `Conclusion`, que solo cierra el contrato.

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_valor_inicial`: un contrato por cada método y uno por cada motivo de nulo (varios contratos en el proceso, proceso sin precio, sin proceso);
  - `test_una_adicion_pendiente_no_se_da_por_inicial`;
  - `test_los_dias_adicionados_suman_todas_las_prorrogas`: dos versiones que corren el fin 30 y 60 días dan 90, aunque la fuente diga 60 o 0;
  - `test_plazo_inicial_no_evaluable`: sin inicio, o con un plazo de cero o menos, queda nulo;
  - `test_solo_entran_las_publicadas_y_en_orden_de_aprobacion`;
  - `test_un_valor_imposible_queda_nulo_y_marcado`: la versión siguiente se compara con la anterior válida.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check`. **Commit** `feat(dbt): fct_modificaciones y el valor y el plazo iniciales`.

### Task 5: `fct_contratos`, integridad y conciliación

**Archivos:** crear `marts/core/fct_contratos.sql`, `transform/tests/{fct_contratos_vuelve_a_la_fuente,fct_modificaciones_vuelve_a_la_fuente,mart_contratos_mensual_sale_de_la_estrella}.sql`; modificar los `.yml`, `exclusiones_contadas.sql`, `dq_resultados.sql`, `reglas_calidad.csv`, `docs/calidad_datos.md`, `tests/test_calidad.py`, `tests/test_estrella.py`.

**Interfaces — produce:** `fct_contratos`: `id_contrato, url_proceso, entidad_key, proveedor_key, modalidad_key, categoria_key, fecha_firma_key, fecha_inicio_key, fecha_fin_key, fecha_firma, fecha_inicio, fecha_fin, estado_contrato, tipo_de_contrato, es_prestacion_servicios, valor_contrato, valor_inicial_estimado, metodo_valor_inicial, valor_adicionado, valor_pagado, plazo_inicial_dias, metodo_plazo_inicial, dias_adicionados, n_modificaciones, n_oferentes, fecha_extraccion`. `n_oferentes` queda nulo si la fuente dice 0 en una modalidad que no es competitiva: ahí el cero no significa que nadie ofertó.

| Prueba que detiene | Qué demuestra |
|---|---|
| `relationships`, una por clave | Todo hecho encuentra su fila en la dimensión |
| `fct_contratos_vuelve_a_la_fuente` | Contrato por contrato, al volver por las dimensiones salen el NIT, la modalidad, la clase, las fechas y el valor del staging: ninguno se pierde, se duplica ni cambia de grupo |
| `fct_modificaciones_vuelve_a_la_fuente` | Lo mismo con las publicadas |
| `mart_contratos_mensual_sale_de_la_estrella` | El mensual se puede recalcular desde `fct_contratos` |

| Regla nueva | Problema | Tratamiento | Hoy | Tope |
|---|---|---|---|---|
| E02 | Modificación sin publicar | Se excluye de `fct_modificaciones` | 22.117 | 30 % |
| N14 | Contrato sin fecha de inicio o de fin | Va a «Sin información» | 4.009 | 10 % |
| N15 | Fecha de inicio o de fin fuera del calendario | Va a «Fuera del calendario» | 290 | 1 % |
| N16 | Valor inicial que no se puede estimar | Queda nulo | 32.929 | 30 % |
| N17 | Plazo inicial que no se puede estimar | Queda nulo | 7.689 | 10 % |

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_ningun_contrato_se_pierde_ni_se_duplica`;
  - `test_una_fecha_fuera_del_calendario_se_cuenta_y_se_conserva`: `2206-01-31` queda en `-2`, con su fecha real y contada en N15;
  - `test_las_pruebas_de_la_estrella_detectan_el_dano[...]`: una fila borrada, una repetida, un peso de más, una clave huérfana y un contrato con la entidad de otro; cada daño hace fallar la prueba que le toca;
  - `test_dq_resultados_cuenta_cada_problema_de_la_muestra`, con las cinco reglas nuevas.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check`. **Commit** `feat(dbt): fct_contratos con integridad y conciliación contra la fuente`.

### Task 6: Exportar la estrella con su guarda

**Archivos:** modificar `src/radar/export/parquet.py`, `tests/test_exportacion.py`, `tests/test_pipeline.py`, `powerbi/README.md`.

**Interfaces — produce:**
- `EXPORTABLES` con las ocho tablas, sus columnas y sus tipos exactos. La fecha de extracción de los metadatos sale de `fct_contratos`;
- `exportar(base: Path, salida: Path) -> list[ResumenExportacion]`: escribe y comprueba los ocho `.parcial`, y solo entonces reemplaza los anteriores;
- la guarda, sobre los `.parcial`: ninguna celda de texto es igual al nombre o al documento de un proveedor protegido, sin mirar mayúsculas, tildes ni espacios. No cuentan los que también son de una entidad compradora o de un proveedor que sí se muestra. El error dice la tabla, la columna y cuántas celdas; nunca el valor.

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_ningun_parquet_trae_a_una_persona_protegida`, sobre la muestra;
  - `test_una_fuga_detiene_la_exportacion[nombre|documento]`: el dato aparece en una columna permitida; no se escribe nada y el mensaje no lo repite;
  - `test_si_una_tabla_falla_no_cambia_ningun_archivo`;
  - `test_el_mensual_conserva_sus_columnas_y_tipos`.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.** En `powerbi/README.md`: las relaciones del modelo, cuál fecha es la activa y el filtro de `dim_fecha`, con el aviso de que se probará en Power BI en la F9.
- [ ] **Paso 4: verificar.** `make check`. **Commit** `feat(export): la estrella en Parquet, con guarda de datos personales`.

### Task 7: Documentación de dbt

**Archivos:** crear `src/radar/documentacion.py`, `tests/test_documentacion.py`; modificar `Makefile` (`make docs`).

**Interfaces — produce:** `publicar(pagina: Path, destino: Path, entorno: Mapping[str, str]) -> None`: revisa la página que arma `dbt docs generate --static` y la deja en `data/docs/index.html`. Falla si trae la sal, la carpeta del repositorio o la del usuario.

- [ ] **Paso 1: escribir las pruebas que fallan:** `test_la_pagina_no_trae_la_sal_ni_rutas_ni_nombres` (sobre la muestra), `test_una_ruta_local_o_la_sal_detienen_la_publicacion` y `test_cada_modelo_y_columna_de_la_estrella_tiene_descripcion`.
- [ ] **Paso 2: verificar que fallan.** **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check`. **Commit** `docs(dbt): página de documentación revisada antes de publicarse`.

### Task 8: Foto real y documentos

- [ ] **Paso 1 (tú):** crear la sal, guardarla en tu gestor de contraseñas, en `.env` y como *secret* de Actions para la F6. Te doy los comandos; el valor no pasa por el chat ni se ve en pantalla.
- [ ] **Paso 2:** `make build`, `make calidad`, `make export` y `make docs` sobre la foto completa. Las cifras deben ser las de «Hechos medidos», que salieron de consultas aparte. `mart_contratos_mensual` queda idéntico al de la v0.2.0: `EXCEPT ALL` en los dos sentidos da cero.
- [ ] **Paso 3:** buscar la sal en `target/`, los registros, la base y los Parquet reales, sin imprimirla. Correr `make test` con la red bloqueada.
- [ ] **Paso 4: actualizar** `diseno_tecnico.md` (§7 con el diagrama nuevo y «Cómo rastrear un número hasta la fuente», §8, §9, §10, §11 y §13), `calidad_datos.md`, `diccionario_datos.md`, `plan_de_trabajo.md`, `README.md`, `data/README.md` y el borrador de la bitácora.
- [ ] **Paso 5: verificar.** `make check`. **Commit** `docs(f5): modelo en estrella medido sobre la foto completa`.

### Task 9: Revisión de Codex y de la sesión principal

- [ ] **Paso 1:** en segundo plano, `codex exec -s read-only` sobre `git diff main...HEAD`. Se le pide buscar: datos personales o la sal en cualquier salida; contratos perdidos o duplicados en una unión; estimaciones que se dan por ciertas; pruebas que pasarían con el código roto; y documentos que contradicen el código.
- [ ] **Paso 2:** clasificar cada hallazgo como «corregir» o «descartar con motivo». Cada corrección empieza por una prueba que **falla** con el código anterior, comprobado en un worktree temporal. Si Codex se queda sin cuota, te aviso y sigo con el mismo método.
- [ ] **Paso 3:** `make check`, y mandar el commit final a la sesión principal. No se sube nada hasta su respuesta.

### Task 10: Tu explicación, PR, fusión y v0.3.0

- [ ] **Paso 1 (tú):** responder con tus palabras lo de abajo. Va a la bitácora tal como lo escribas, y te digo qué corregir.
- [ ] **Paso 2:** `pyproject.toml` y `uv.lock` a 0.3.0; abrir el PR con su milestone y la evidencia; esperar el CI en verde.
- [ ] **Paso 3:** `gh pr merge <n> --squash --author-email 354748412+francode8@users.noreply.github.com --match-head-commit <sha>`, y comprobar que el autor en `main` es el noreply.
- [ ] **Paso 4:** desde `main`, `make build` y `make export`; publicar la v0.3.0 como *latest* con las filas, la fecha y el SHA-256 de cada archivo; bajar los ocho desde `releases/latest/download/` y comparar.
- [ ] **Paso 5:** cerrar los milestones y dejar en las notas compartidas las decisiones y lo diferido, con lo que la F6 debe saber de la sal.

## Qué vas a poder explicar

- **Qué es el grano** y cuál es el de cada tabla (Tasks 2 a 5).
- **Hecho frente a dimensión** (Tasks 3 a 5).
- **Clave natural frente a sustituta,** y por qué el contrato no lleva una (Tasks 1 y 3).
- **SCD tipo 1 y tipo 2,** y cuál usamos (Tasks 2 y 3).
- **Fechas con rol:** firma, inicio y fin (Tasks 3 y 5).
- **El miembro desconocido** (Tasks 3 y 5).
- **Pregunta de entrevista:** *¿Por qué un modelo en estrella y no una tabla plana?*
