# Radar de Contratación Pública · Plan de trabajo

> **Estado:** borrador v0.1 para aprobación · 21-dic-2026
> **Supuesto de ritmo:** 10–12 horas por semana → unas 10 semanas hasta la v1.0.
> **Documentos hermanos:** [Propuesta de valor](propuesta_de_valor.md) · [Diseño técnico](diseno_tecnico.md)

---

## 1. Resumen

- **11 fases** (F0–F10) y **7 versiones** (v0.1 → v1.0). Desde la v0.1 ya hay algo que mostrar.
- **Sí, por ramas**, con un flujo simple (GitHub Flow): una rama corta por entregable, un PR hacia `main`, CI en verde, fusión, y una etiqueta de versión en cada hito.
- Cada fase termina con algo que **funciona** y que **puedes explicar**. Lo segundo es tan importante como lo primero.

---

## 2. Cómo vamos a trabajar para que aprendas haciendo

Cada tarea sigue el mismo ciclo:

1. **Entender.** Antes de escribir código explico el concepto y el porqué (por ejemplo, qué es el grano de una tabla y qué pasa si lo eliges mal).
2. **Intentar.** Escribes tú la primera versión, aunque quede incompleta, o la escribimos juntos paso a paso.
3. **Revisar.** Abres un PR y revisamos el diff: qué sobra, qué falta, qué se puede romper.
4. **Explicar.** Me cuentas con tus palabras qué hace y por qué. Si no puedes, no se fusiona todavía.
5. **Registrar.** Tres a cinco líneas en `docs/bitacora.md`: qué hice, qué aprendí, qué decidí y por qué.

> **Regla de oro:** nada entra a `main` que no puedas explicar línea por línea en una entrevista.

Las decisiones de peso quedan en un ADR corto (*Architecture Decision Record*) en `docs/decisiones/`: contexto, opciones, decisión y consecuencias. Los primeros:

| ADR | Decisión |
|---|---|
| 001 | DuckDB como base analítica (y no PostgreSQL) |
| 002 | dbt para la transformación |
| 003 | Foto completa semanal y método para adiciones y modificaciones |
| 004 | Parquet en GitHub Releases como fuente de Power BI |
| 005 | Seudonimización de personas naturales |

En una entrevista, los ADR y la bitácora valen tanto como el código: muestran criterio.

---

## 3. Estrategia de ramas

### El flujo: GitHub Flow

- **`main` siempre funciona.** Está protegida: solo entra código por PR con el CI en verde.
- **Ramas cortas, una por entregable.** Viven de 1 a 5 días, nacen de `main` y vuelven a `main`.
- **Nombres:** `tipo/fN-descripcion-corta`. Tipos: `feat` (funcionalidad), `fix` (corrección), `docs`, `test`, `refactor`, `ci`, `chore` (mantenimiento).
  Ejemplos: `feat/f3-extraccion-api`, `fix/f3-reintentos-429`, `docs/f1-diccionario-datos`.
- **Commits pequeños** con *Conventional Commits*: `feat(extract): paginar con $offset y $order estable`.
- **PR con plantilla:** qué cambia · por qué · cómo se probó · evidencia (consulta o captura) · checklist (pruebas, documentación, sin datos personales).
- **Fusión:** *squash and merge* (un commit limpio por PR en `main`) y se borra la rama.
- **Versiones:** etiqueta semántica y GitHub Release con notas en cada hito. Es tu historial visible para reclutadores.
- **Organización:** un issue por tarea, un *milestone* por fase y un tablero de GitHub Projects (Pendiente → En curso → En revisión → Hecho).

**Lo que nunca va en Git:** datos (`data/`), archivos `*.duckdb`, `.env` y la caché de Power BI. Los datos viajan en GitHub Releases.

**¿Por qué no GitFlow?** Sus ramas `develop`, `release` y `hotfix` sirven a equipos que mantienen varias versiones en producción. En un proyecto individual con entrega continua solo agregan ceremonia.

### Cómo se ve

```mermaid
gitGraph
    commit id: "F0 cimientos"
    branch f1-perfilamiento
    commit id: "perfil SQL"
    commit id: "diccionario"
    checkout main
    merge f1-perfilamiento
    branch f2-corte-vertical
    commit id: "extraccion minima"
    commit id: "dbt minimo"
    commit id: "visual Power BI"
    checkout main
    merge f2-corte-vertical tag: "v0.1.0"
    branch f3-extraccion
    commit id: "paginacion"
    commit id: "reintentos"
    checkout main
    merge f3-extraccion
```

*(En el diagrama las ramas van sin prefijo; en Git se llaman `docs/f1-perfilamiento`, `feat/f2-corte-vertical`, etc.)*

### El ciclo en comandos

```bash
# 1. Partir siempre de main actualizado
git switch main && git pull

# 2. Crear la rama del entregable
git switch -c feat/f3-extraccion-api

# 3. Trabajar en commits pequeños (revisando qué entra)
git add -p
git commit -m "feat(extract): paginar con \$offset y \$order estable"

# 4. Publicar la rama y abrir el PR
git push -u origin feat/f3-extraccion-api
gh pr create --fill

# 5. Con el CI en verde y la revisión hecha: squash merge y borrar la rama
gh pr merge --squash --delete-branch

# 6. Volver a main actualizado
git switch main && git pull
```

---

## 4. Mapa de fases

| Fase | Qué se logra | Rama(s) principal(es) | Versión | Semana |
|---|---|---|---|---|
| F0 | Cimientos: repo, entorno, convenciones, token, Power BI instalado | `chore/f0-cimientos` | — | 1 |
| F1 | Conocer la fuente: perfilamiento y diccionario | `docs/f1-perfilamiento` | — | 1–2 |
| F2 | Corte vertical: un hilo de punta a punta hasta Power BI | `feat/f2-corte-vertical` | v0.1.0 | 2 |
| F3 | Extracción robusta de las 5 fuentes | `feat/f3-extraccion` | — | 3 |
| F4 | Staging y calidad de datos | `feat/f4-staging-y-calidad` | v0.2.0 | 4 |
| F5 | Modelo en estrella | `feat/f5-modelo-en-estrella` | v0.3.0 | 5 |
| F6 | Actualización semanal automática | `ci/f6-actualizacion-semanal` | v0.4.0 | 5–6 |
| F7 | Indicadores | `feat/f7-indicadores` | — | 6 |
| F8 | Reglas, puntaje y validación de alertas | `feat/f8-reglas` | v0.5.0 | 7 |
| F9 | Tablero Power BI | `feat/f9-modelo-semantico` · `feat/f9-paginas` | v0.6.0 | 8–9 |
| F10 | Caribe completo y publicación | `feat/f10-caribe` · `docs/f10-publicacion` | v1.0.0 | 10 |

Dos decisiones de orden que vale la pena entender:
- **Corte vertical antes de profundizar (F2).** Un hilo delgado que atraviesa todas las capas descubre temprano los problemas de integración, sobre todo Power BI en el Mac. Es más barato que descubrirlos en la semana 8.
- **Automatización antes de indicadores (F6).** Así el pipeline acumula semanas de historia (las novedades semanales) mientras construyes el resto, y los problemas de producción aparecen pronto.

---

## 5. Fases en detalle

### F0 · Cimientos (semana 1)

**Objetivo:** un repositorio profesional listo para trabajar, aunque todavía no tenga datos.

- [ ] Crear el repo en GitHub con un nombre sin espacios ni tildes (`radar-contratacion`): evita errores de rutas en dbt, Power BI y la máquina virtual.
- [ ] Proteger `main`: solo por PR y con el CI en verde.
- [ ] Entorno con `uv` y la versión de Python fijada (`uv python pin`). dbt-core 1.12 ya soporta Python 3.14.
- [ ] Estructura de carpetas, `.gitignore`, `pyproject.toml`, `Makefile`, README esqueleto, licencia MIT para el código.
- [ ] Calidad de código: `ruff`, `pytest` y `pre-commit` con detector de secretos.
- [ ] CI mínimo (`ci.yml`) que corre lint y pruebas en cada PR.
- [ ] Token de aplicación en datos.gov.co → `.env` local y *secret* en GitHub.
- [ ] Plantillas de PR e issues; milestones por fase; tablero de GitHub Projects.
- [ ] Decidir dónde corre Power BI (máquina virtual o PC) e instalar Power BI Desktop.
- [ ] Los tres documentos de planeación ya están en `docs/`: entran en el primer commit.

**Entregables:** repo con estructura, CI funcionando y Power BI Desktop instalado.
**Terminado cuando:** un PR de prueba pasa el CI y se fusiona con *squash*.
**Debes poder explicar:** qué es una rama y un PR; por qué proteger `main`; para qué sirve `uv.lock`; por qué los secretos nunca van en Git.
**Pregunta de entrevista:** *¿Cómo garantizas que otra persona pueda reproducir tu proyecto?*

---

### F1 · Conocer la fuente (semanas 1–2)

**Objetivo:** entender los datos antes de modelarlos.

- [ ] Leer el [manual de datos abiertos de Colombia Compra Eficiente](https://colombiacompra.gov.co/wp-content/uploads/2024/09/manual_de_datos_abiertos_actualizado.pdf) y la ficha de cada dataset.
- [ ] Traer una muestra (Atlántico, 2025) a DuckDB y perfilarla con SQL: nulos, cardinalidades, dominios, rangos, duplicados.
- [ ] Validar 10 contratos contra la interfaz de SECOP II (`urlproceso`):
  - ¿`valor_del_contrato` es el valor inicial o el actual con adiciones?
  - ¿Qué significa exactamente `valor_modificacion`?
  - ¿En qué zona horaria están las fechas? (afecta la regla R10)
  - ¿`respuestas_al_procedimiento` cuenta ofertas presentadas? (afecta la regla R03)
- [ ] Confirmar el cruce contrato ↔ proceso (`proceso_de_compra` = `id_del_portafolio`, o el `id_contrato` de procesos).
- [ ] Medir cuánto tarda traer adiciones y modificaciones por lotes de `id_contrato` frente a la descarga masiva → ADR-003.
- [ ] Escribir el diccionario de datos (solo columnas que usaremos): definición, tipo, % de nulos, ejemplos, problemas.
- [ ] Listar los problemas de calidad encontrados (base de las reglas Q).

**Entregables:** `notebooks/01_perfilamiento.ipynb` (o `sql/exploracion/`), `docs/diccionario_datos.md`, `docs/perfilamiento.md`, ADR-003.
**Terminado cuando:** puedes responder sin mirar cuántos contratos hay, qué campos son confiables y cuáles no, cuál es la clave del contrato y cómo se relacionan contratos, procesos y modificaciones.
**Debes poder explicar:** SoQL básico (`$select`, `$where`, `$group`, `$order`, `$limit`/`$offset`); qué es perfilar datos; por qué la contratación directa del Atlántico parece 84% y qué esconde ese número.
**Pregunta de entrevista:** *Cuéntame un problema de calidad que encontraste y cómo lo trataste.*

---

### F2 · Corte vertical (semana 2) → v0.1.0

**Objetivo:** demostrar que toda la cadena funciona con lo mínimo, antes de invertir en cada capa. El riesgo principal a eliminar: Power BI (en la máquina virtual o el PC) leyendo los Parquet.

- [ ] Script mínimo: contratos del Atlántico de un año → Parquet.
- [ ] Proyecto dbt conectado a DuckDB: una *source*, un modelo de staging y un mart (`mart_contratos_mensual`).
- [ ] Exportar el mart a Parquet.
- [ ] Power BI lee ese Parquet en local y desde un release de prueba, y muestra un visual.
- [ ] `make pipeline` ejecuta todo.

**Entregables:** cadena funcionando y release v0.1.0 con el Parquet del mart. Las capturas del tablero llegan en la F9.
**Terminado cuando:** un clon limpio del repo más `make pipeline` produce el Parquet y Power BI lo lee.
**Debes poder explicar:** el flujo completo en un minuto; por qué un corte vertical antes de profundizar.
**Pregunta de entrevista:** *¿Cómo reduces el riesgo en un proyecto de datos?*

---

### F3 · Extracción robusta (semana 3)

**Objetivo:** extracción confiable, repetible y auditable de las cinco fuentes.

- [ ] Cliente Socrata: paginación con `$order` estable, reintentos con espera exponencial (429, 5xx), timeouts, token por encabezado.
- [ ] `$select` con lista blanca de columnas (minimización de datos personales).
- [ ] Contrato de esquema: falla con un mensaje claro si la fuente cambia columnas.
- [ ] Conciliación de conteos y `_manifiesto.json`.
- [ ] Parámetros en `config/alcance.yml` (departamentos, años).
- [ ] Adiciones, modificaciones y proveedores con el método del ADR-003.
- [ ] Pruebas unitarias con respuestas simuladas, sin llamar a la API.
- [ ] Logs útiles: páginas, filas, segundos.

**Entregables:** `src/radar/extract/`, pruebas y `data/raw/` poblado.
**Terminado cuando:** correr dos veces el mismo día da el mismo resultado y las pruebas pasan sin internet.
**Debes poder explicar:** paginación y por qué se ordena; espera exponencial; idempotencia; por qué Parquet y no CSV; por qué foto completa y no incremental, y cuándo cambiarías.
**Pregunta de entrevista:** *¿Qué pasa si la API se cae a mitad de la descarga?*

---

### F4 · Staging y calidad (semana 4) → v0.2.0

**Objetivo:** datos limpios, tipados y con su calidad medida.

- [ ] Modelos `stg_secop__contratos`, `__procesos`, `__adiciones`, `__modificaciones`, `__proveedores`: tipos, nombres, `"No Definido"` → NULL, espacios, NIT normalizado.
- [ ] Seed `mapa_modalidades`: cada modalidad de la fuente → grupo (competitiva, directa, régimen especial, otra).
- [ ] Seeds de referencia: SMMLV, IPC, festivos, periodos de Ley de Garantías, UNSPSC.
- [ ] Pruebas dbt (`unique`, `not_null`, `accepted_values`, `relationships`) y pruebas singulares de rangos y fechas.
- [ ] `source freshness`.
- [ ] Reglas Q01–Q06 y tabla `dq_resultados`.
- [ ] Datos de muestra sin datos personales para el CI; `dbt build` en el CI.

**Entregables:** modelos de staging, seeds, pruebas y `docs/calidad_datos.md` con el % de registros afectado por cada problema.
**Terminado cuando:** `dbt build` pasa y cada exclusión de registros está contada y documentada.
**Debes poder explicar:** la diferencia entre una prueba que detiene y una que avisa; por qué marcar los datos malos en lugar de borrarlos; qué es un seed; `ref()` y el grafo de dependencias.
**Pregunta de entrevista:** *¿Cómo sabes que tus números son correctos?*

---

### F5 · Modelo en estrella (semana 5) → v0.3.0

**Objetivo:** modelo dimensional con grano explícito, listo para BI.

- [ ] Escribir el grano de cada tabla en su `.yml` **antes** del SQL.
- [ ] Dimensiones: `dim_entidad`, `dim_proveedor` (seudonimizada), `dim_fecha` (festivos, día hábil, cierre de vigencia, Ley de Garantías), `dim_modalidad`, `dim_categoria`.
- [ ] Intermedios: `int_contratos__proveedor` (quién es y si muestra su nombre), `int_modificaciones__publicadas` (qué versiones valen y en qué orden) e `int_contratos__inicial` (cuánto valía y duraba al firmarse).
- [ ] Hechos: `fct_contratos` y `fct_modificaciones`.
- [ ] Claves sustitutas, miembro desconocido (-1) e integridad referencial probada.
- [ ] La sal de los seudónimos, fuera de todo archivo que se publique → ADR-005.
- [ ] Conciliación de totales staging ↔ marts.
- [ ] Descripciones en dbt y sitio de documentación.

**Entregables:** marts del núcleo, diagrama actualizado y documentación de dbt.
**Terminado cuando:** cualquier número de un mart se puede rastrear hasta la fuente y las pruebas de integridad pasan.
**Debes poder explicar:** grano; hecho frente a dimensión; clave natural frente a sustituta; SCD tipo 1 y tipo 2, y cuál usaste; fechas con rol; miembro desconocido.
**Pregunta de entrevista:** *¿Por qué un modelo en estrella y no una tabla plana?*

---

### F6 · Actualización semanal (semanas 5–6) → v0.4.0

**Objetivo:** el sistema se actualiza solo y avisa si algo falla.

- [ ] Workflow `actualizacion_semanal.yml`: lunes a las 06:17 de Bogotá, con dos respaldos (lunes a las 12:17 y martes a las 06:17), y ejecución manual.
- [ ] *Secrets* en GitHub: el token y la sal, la misma del `.env`.
- [ ] Puerta de calidad: si falla una prueba que detiene, no se publica nada.
- [ ] Comprobar que la sal no cambió: los contratos que ya estaban en el release anterior deben conservar la clave de su proveedor. Se acepta hasta el 1 %, porque una cesión también la cambia ([ADR-006](decisiones/ADR-006-publicacion-semanal.md)).
- [ ] Exportar marts a Parquet y publicar un release fechado marcado como *latest*.
- [ ] Novedades de la semana: comparar con el release anterior (contratos nuevos, modificaciones nuevas, cambios de estado y contratos que ya no están).
- [ ] Resumen en la página del job e insignia de estado en el README.
- [ ] La regla de 60 días sin actividad: el release semanal es la actividad, sin *keepalive* ([ADR-006](decisiones/ADR-006-publicacion-semanal.md)).
- [ ] Workflow `docs.yml`: la documentación de dbt en GitHub Pages, hecha con la muestra inventada.

**Entregables:** dos corridas automáticas exitosas seguidas.
**Terminado cuando:** sin tocar nada, el lunes aparece un release nuevo con datos frescos.
**Debes poder explicar:** cron y zonas horarias; *secrets*; para qué sirve una puerta de calidad; qué pasa cuando algo falla.
**Pregunta de entrevista:** *¿Cómo monitoreas un pipeline en producción?*

---

### F7 · Indicadores (semana 6)

**Objetivo:** el catálogo I01–I12 calculado, probado y documentado.

- [ ] `ind_entidad_anual` (una fila por medida, también la concentración) e `ind_proceso` (oferentes y ventana de ofertas). `ind_concentracion` ya no hace falta ([plan de la F7](planes/2026-12-23-f7-indicadores.md), decisión 1).
- [ ] I11 no se publica, y la ficha dice por qué. I12 llegó con las alertas, en la F8.
- [ ] Valores en pesos constantes con el IPC.
- [ ] Mínimo de 30 contratos para mostrar un indicador (nada de conclusiones con n pequeño).
- [ ] Pruebas: HHI entre 0 y 10.000; porcentajes entre 0 y 1; las participaciones suman 1.
- [ ] Ficha de cada indicador en `docs/indicadores.md`: definición, fórmula, interpretación, límites.
- [ ] Tres hallazgos preliminares escritos (borrador del informe).

**Terminado cuando:** cada indicador tiene ficha, prueba y un ejemplo verificado a mano.
**Debes poder explicar:** el HHI y por qué usa cuadrados; por qué segmentar la contratación directa; pesos corrientes frente a constantes; el sesgo de adopción de SECOP II.
**Pregunta de entrevista:** *Dame un hallazgo que te sorprendió y cómo lo validaste.*

---

### F8 · Reglas, puntaje y validación (semana 7) → v0.5.0

**Objetivo:** alertas explicables, calibradas y validadas.

- [ ] Seed `reglas_alerta.csv` con R01–R10, versión 1.
- [ ] Un modelo por regla (`alerta_r01_adicion_valor.sql`, …) que produce contrato, regla, valor observado, umbral, si se activa (vacío, si no se puede evaluar) y una explicación en texto.
- [ ] `fct_alertas` y `dim_regla`, puntaje y prioridad en `fct_contratos`, e I12 en `ind_entidad_anual`. Se listan solo las alertas de los contratos con empresas ([ADR-007](decisiones/ADR-007-que-alertas-se-publican.md)).
- [ ] Una ficha por regla en `docs/alertas.md`, con su norma, sus explicaciones legítimas y una consulta para repetirla desde el crudo.
- [ ] Calibración: distribución del puntaje y corte de prioridad Alta según capacidad de revisión.
- [ ] Validación manual, a ciegas y en cuatro rondas (`make validacion`): 40 contratos en prioridad Alta y 40 sin alerta, comparados con SECOP II → `docs/validacion_alertas.md`. Nada se publica antes.
- [ ] Revisión de lenguaje: el glosario aplicado en todos los textos.

**Terminado cuando:** cada alerta se explica sola en una frase y la validación está documentada.
**Debes poder explicar:** regla frente a modelo estadístico; falsos positivos y falsos negativos; cuándo sirve un umbral por percentil y cuándo es mejor el de la norma; el z robusto con mediana y MAD; cómo pondera el puntaje; qué harías con ML en una v2.
**Pregunta de entrevista:** *¿Encontraste corrupción?* (respuesta modelo en la [propuesta de valor](propuesta_de_valor.md#mensajes-listos))

---

### F9 · Tablero Power BI (semanas 8–9) → v0.6.0

**Objetivo:** un tablero que responde P1–P6 en menos de dos minutos de lectura. El paso a paso está en el [plan de la F9](planes/2027-01-02-f9-tablero.md).

- [x] Boceto de las 8 páginas antes de construir: [`tablero.md`](tablero.md).
- [ ] Power Query: parámetro de origen (local o release) e importación de los Parquet. Que todas las consultas lean el mismo release, aunque salga otro en la mitad.
- [ ] Modelo semántico: relaciones uno a muchos en una dirección, `dim_fecha` marcada, relaciones inactivas para inicio y fin, claves ocultas, tabla de medidas.
- [ ] Medidas DAX del [diseño técnico §13](diseno_tecnico.md#13-tablero-power-bi).
- [ ] Drill-through a las fichas de entidad y de proveedor; tooltips explicativos.
- [ ] Tema JSON, accesibilidad (contraste, texto alternativo, orden de tabulación) y aviso en cada página.
- [ ] Guardar como PBIP; exportar PDF y capturas.
- [ ] Prueba con un usuario externo: ¿responde las preguntas sin ayuda?

**Terminado cuando:** alguien externo responde P1–P6 usando solo el tablero.
**Debes poder explicar:** contexto de filtro frente a contexto de fila; `CALCULATE`; transición de contexto; iteradores como `SUMX`; `USERELATIONSHIP`; qué calcular en SQL y qué en DAX; modo Import.
**Pregunta de entrevista:** *¿Qué medida DAX te costó más y por qué?*

---

### F10 · Caribe y publicación (semana 10) → v1.0.0

**Objetivo:** el alcance completo y un proyecto que se presenta solo.

- [ ] Ampliar `alcance.yml` a los 8 departamentos; revisar tiempos, tamaños y pruebas.
- [ ] Página comparativa entre departamentos, normalizada (por entidad o por valor).
- [ ] README final: pregunta, hallazgos clave, arquitectura, cómo ejecutarlo, capturas, límites y aviso.
- [ ] Informe de hallazgos (2–4 páginas, PDF) con lenguaje responsable.
- [ ] Video demo de 2–3 minutos.
- [ ] Release v1.0.0 y post en LinkedIn. Publicación en la web solo si hay cuenta de Power BI de trabajo o de estudio.

**Terminado cuando:** un reclutador entiende el proyecto en 60 segundos leyendo el README.

---

## 6. Calendario

| Fase | S1 | S2 | S3 | S4 | S5 | S6 | S7 | S8 | S9 | S10 |
|---|---|---|---|---|---|---|---|---|---|---|
| F0 Cimientos | ■ | | | | | | | | | |
| F1 Conocer la fuente | ■ | ■ | | | | | | | | |
| F2 Corte vertical | | ■ | | | | | | | | |
| F3 Extracción | | | ■ | | | | | | | |
| F4 Staging y calidad | | | | ■ | | | | | | |
| F5 Modelo en estrella | | | | | ■ | | | | | |
| F6 Actualización semanal | | | | | ■ | ■ | | | | |
| F7 Indicadores | | | | | | ■ | | | | |
| F8 Alertas | | | | | | | ■ | | | |
| F9 Power BI | | | | | | | | ■ | ■ | |
| F10 Caribe y publicación | | | | | | | | | | ■ |

Con menos horas por semana, el orden se mantiene y las semanas se estiran. Nunca se salta F1 ni F2.

---

## 7. Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| Power BI no corre en el Mac | Alta (solo existe para Windows) | Alto | Decidir máquina virtual o PC en F0 y probarlo en F2 |
| La API limita o cambia | Media | Alto | Token, reintentos, contrato de esquema, falla visible en el CI |
| Campos ambiguos (valor inicial o actual) | Alta | Alto | Validación manual contra SECOP en F1 |
| Mala calidad de los datos | Alta | Medio | Capa de calidad, exclusiones contadas, reglas Q separadas del puntaje |
| Sesgo por adopción de SECOP II | Alta | Medio | Tendencias desde 2021 y nota metodológica |
| Que una alerta se lea como acusación | Media | Muy alto | Glosario, aviso en cada página, validación documentada, seudonimización |
| Exposición de datos personales | Media | Alto | Lista blanca de columnas, seudónimos con sal, ítem en el checklist del PR |
| Crecimiento del alcance | Alta | Medio | No-metas explícitas; las ideas nuevas van al backlog de v2 |
| Workflows programados desactivados a los 60 días | Baja | Medio | El release semanal cuenta como actividad; comprobarlo al cumplir 60 días sin commits ([ADR-006](decisiones/ADR-006-publicacion-semanal.md)) |
| GitHub atrasa o pierde la corrida del lunes | Alta | Bajo | Dos respaldos, ejecución manual, fecha de los datos en el README y qué mirar en la [guía de operación](operacion.md) |
| Abandono a mitad de camino | Media | Alto | Un hito mostrable cada 1–2 semanas; la v0.1 ya se puede enseñar |

---

## 8. Definición de terminado de la v1.0

- [ ] `make pipeline` funciona en un clon limpio siguiendo solo el README.
- [ ] La actualización semanal lleva al menos 4 corridas exitosas.
- [ ] Todas las pruebas de dbt y pytest pasan; ningún registro se excluye sin quedar contado.
- [ ] Cada indicador y cada regla tiene ficha, prueba y ejemplo verificado a mano.
- [ ] La validación de alertas está documentada.
- [ ] El tablero responde P1–P6 y tiene el aviso en cada página.
- [ ] No hay datos personales en el repositorio, en los Parquet publicados ni en el tablero.
- [ ] README, informe de hallazgos y video publicados.
- [ ] Puedes explicar cada decisión (ADR) y cada línea de código.

---

## 9. Después de la v1.0

| Versión | Qué agrega | Para quién |
|---|---|---|
| v1.1 | Facturas (`ibyt-yi2f`): facturado, confirmado como pagado y fecha estimada de pago por entidad | Banca y factoring |
| v1.2 | Cobertura nacional con carga incremental | Escala |
| v2 | SECOP I y SECOP Integrado (`rpmr-utcd`) para los años previos a la adopción | Series largas |
| v2 | Resolución de entidades de proveedores y detección no supervisada como complemento a las reglas | Riesgo avanzado |
| v2 | Alertas por correo con las novedades de la semana; página pública con DuckDB-WASM | Usuarios recurrentes |
