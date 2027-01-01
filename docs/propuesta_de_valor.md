# Radar de Contratación Pública · Propuesta de valor

> Atlántico y Caribe colombiano · borrador v0.1 · 21-dic-2026
> **Documentos hermanos:** [Plan de trabajo](plan_de_trabajo.md) · [Diseño técnico](diseno_tecnico.md)
> Las cifras del Atlántico salen del pipeline, con la foto del 22-dic-2026 ([cómo se calculan](indicadores.md)). Las marcadas con † son de todo el país: salen de una consulta a la API el 21-dic-2026, sin limpiar.

---

## En una frase

Convierte los ~700 mil contratos del Caribe colombiano publicados en SECOP II en indicadores claros sobre cómo contrata cada entidad, y en una lista priorizada y explicada de contratos que merecen una segunda mirada.

## Pitch de 30 segundos

> "SECOP II publica todos los contratos públicos de Colombia, pero en bruto: casi seis millones de filas, 95 columnas, errores de captura y ninguna métrica lista. Construí un radar que cada semana descarga los contratos del Atlántico y el Caribe, los limpia, los organiza en un modelo en estrella y calcula indicadores como el peso de la contratación directa, la concentración de proveedores y las adiciones. Encima funciona un motor de reglas, como los instrumentos de riesgo de auditoría, que prioriza los contratos con patrones atípicos y explica por qué. No señala culpables: le dice a un auditor, a un banco o a una consultora por dónde empezar a mirar."

---

## El problema

**1. Los datos son públicos, pero no son información.**
SECOP II tiene 5,77 millones de contratos con 95 columnas cada uno, con campos en "No Definido", fechas vacías y valores en cero o con ceros de más †. Quien necesita una respuesta descarga, limpia a mano en Excel y repite el mes siguiente, sin trazabilidad.

**2. Los indicadores ingenuos engañan.**
En el Atlántico, el 84 % de los contratos firmados son de contratación directa. Dicho así suena alarmante. Pero el 98 % de esos contratos directos son de prestación de servicios, casi todos con personas naturales que apoyan la gestión de la entidad. Sin ellos, la directa es el 18 %. Los 3.834 contratos directos que **no** son de prestación de servicios (el 2 % del conteo) suman $10,8 billones: más de la mitad del valor contratado de forma directa. Y de ese valor, $8,1 billones están en 73 contratos extremos. Esa es la conversación que vale la pena, y solo aparece cuando el indicador se segmenta.

**3. Nadie puede revisarlo todo.**
Solo el Atlántico tiene 193.681 contratos. Uno de cada tres procesos competitivos que terminaron en contrato tuvo un solo oferente (3.144 de 9.333). Un equipo de auditoría o de cumplimiento necesita saber por dónde empezar, y poder justificar por qué empezó ahí.

## Por qué ahora

- SECOP II ya tiene adopción madura: desde 2021 hay series comparables por entidad.
- Las elecciones territoriales de 2027 traerán de nuevo restricciones de Ley de Garantías. Un radar semanal permite ver cómo se anticipa la contratación antes de esos periodos.
- Cumplimiento, banca y consultoría piden cada vez más debida diligencia basada en datos de terceros que contratan con el Estado.

---

## Para quién, y qué pregunta paga cada uno

| Cliente | La pregunta por la que paga | Lo que el radar le entrega |
|---|---|---|
| Consultoras de riesgo, forensic y auditoría | ¿Este proveedor o contraparte depende de contratos públicos? ¿Con qué patrones? | Ficha de proveedor con historial, entidades clientes y alertas asociadas |
| Auditoría interna, control interno y entes de control | ¿Dónde enfoco la revisión si no puedo revisarlo todo? | Lista priorizada por puntaje, con la evidencia de cada regla (muestreo basado en riesgo) |
| Cumplimiento en empresas | ¿Qué exposición tienen mis terceros a la contratación pública? (programas de transparencia y ética empresarial, debida diligencia de contrapartes) | Ficha de proveedor, concentración y alertas |
| Banca y factoring | ¿Qué tan dependiente es mi cliente de una sola entidad? ¿Cómo ejecuta y paga esa entidad? | Concentración proveedor–entidad y ejecución financiera (pagos con facturas en la v1.1) |
| Empresas que le venden al Estado | ¿Quién compra lo que vendo, cuánto, por qué modalidad y quién es mi competencia? | Mercado por categoría UNSPSC, entidades compradoras y participación de competidores |
| Gobernaciones, alcaldías y oficinas de planeación | ¿Cómo me comparo con entidades pares? | Ficha de entidad frente a sus pares |
| Organizaciones de transparencia, veedurías y periodismo de datos | ¿Qué merece seguimiento ciudadano o una investigación? | Alertas explicadas con enlace directo al expediente |
| **Empleadores (la audiencia inmediata)** | ¿Esta persona puede llevar un problema real de datos de punta a punta? | El repositorio, el tablero y la documentación como evidencia |

---

## Lienzo de propuesta de valor

Cliente principal: un analista de riesgo, auditoría o cumplimiento.

**Lo que necesita hacer:** priorizar qué revisar con recursos limitados · hacer debida diligencia de un tercero · responder ante un comité con evidencia · entender un mercado o una entidad.

| Su dolor | Cómo lo alivia el radar | Dónde se ve |
|---|---|---|
| Datos crudos y sucios | Limpieza automática y calidad medida, no supuesta | Página "Calidad y metodología" |
| Trabajo manual que no se puede repetir | Pipeline reproducible que se actualiza solo cada lunes | Releases semanales e insignia de estado |
| No saber qué es "normal" | Umbrales que salen de la norma, o de los contratos parecidos; comparación con entidades pares | Fichas de regla y de entidad |
| Riesgo reputacional de señalar sin base | Lenguaje de alertas, explicación por regla, enlace al expediente y validación documentada | Radar de alertas y aviso en cada página |
| Poco tiempo | Puntaje y prioridad: primero lo que acumula varias señales | Lista priorizada |

| Lo que espera ganar | Cómo lo crea el radar |
|---|---|
| Una lista corta y justificada | Prioridad Alta calibrada a la capacidad de revisión |
| Comparar con pares | Indicadores normalizados por entidad, año y modalidad |
| Enterarse de lo nuevo sin buscarlo | Novedades de la semana: contratos, adiciones y alertas nuevas |
| Poder defender una conclusión | Linaje de cada número hasta la fuente, reglas versionadas y ADRs |

---

## Qué entrega

| Producto | Formato | Para quién |
|---|---|---|
| Tablero de 8 páginas | Power BI (PBIP + PDF) | Analistas y directivos |
| Base analítica | DuckDB y Parquet descargables (CC BY-SA 4.0) | Analistas técnicos |
| Catálogo de indicadores y reglas | Markdown y seed versionado | Auditores y metodólogos |
| Reporte de calidad de datos | Página del tablero y documento | Todos |
| Informe de hallazgos | PDF de 2–4 páginas | Directivos y prensa |
| Documentación técnica | Sitio de dbt con linaje, README y ADRs | Equipos técnicos y reclutadores |
| Novedades semanales | Release semanal | Usuarios recurrentes |

---

## Por qué no es "otro dashboard"

1. **Empieza por una pregunta de negocio**, no por un dataset.
2. **Es un sistema, no un archivo:** pipeline reproducible con un comando y actualización automática.
3. **Alertas explicables:** cada una dice qué regla se activó, con qué valor, contra qué umbral y por qué importa.
4. **Calidad medida y visible:** cada registro excluido está contado y explicado.
5. **Indicadores que no engañan:** contratación directa segmentada, pesos constantes, mínimos de contratos y advertencia sobre la adopción de SECOP II.
6. **Ética desde el diseño:** lenguaje responsable, seudonimización de personas naturales, columnas sensibles que nunca se descargan.
7. **Ingeniería profesional:** ramas, PRs, CI, pruebas, versiones y decisiones documentadas.

---

## Qué demuestra

| Habilidad | Evidencia en el repositorio | Cómo lo cuentas en una frase |
|---|---|---|
| SQL | Modelos dbt con CTE, funciones de ventana, medianas | "Encontré compras seguidas al mismo proveedor en ventanas de 30 días, uniendo la tabla consigo misma" |
| Modelado dimensional | `fct_contratos` y sus dimensiones, grano documentado, fechas con rol | "Diseñé una estrella con grano de contrato y tres roles de fecha" |
| ETL / ingeniería de datos | Extractor con paginación, reintentos, idempotencia y manifiesto | "La extracción es idempotente y concilia conteos con la fuente" |
| Calidad de datos | Pruebas dbt, `dq_resultados`, página de calidad | "Ningún registro se excluye sin quedar contado y explicado" |
| Power BI y DAX | Proyecto PBIP, relaciones inactivas, drill-through | "Con `USERELATIONSHIP` analizo por fecha de firma, de inicio o de fin" |
| Reglas de riesgo | Catálogo versionado, puntaje, validación manual | "Validé 80 casos a mano y documenté cuántos confirmaban el patrón" |
| Python | Cliente de API con pruebas `pytest` y respuestas simuladas | "Las pruebas de la extracción corren sin internet" |
| Automatización | GitHub Actions, releases semanales, puerta de calidad | "Se actualiza cada lunes y no publica si falla una prueba" |
| Git y trabajo en equipo | Historial de PRs, plantillas, versiones | "Trabajé como en un equipo: ramas cortas, PR y revisión" |
| Comunicación y ética | README, informe, glosario, aviso | "Hablo de alertas, nunca de corrupción, y explico por qué" |

---

## Puertas que abre

**Roles:** analista de datos de riesgo · analista de auditoría basada en datos · analytics engineer · analista o desarrollador BI (Power BI) · analista de cumplimiento y prevención de fraude · analista de inteligencia de mercado B2G (empresas que venden al Estado) · analista en organizaciones de transparencia y periodismo de datos.

**Palabras clave para vacantes y filtros automáticos:** SQL · dbt · DuckDB · Python · ETL/ELT · modelado dimensional · modelo en estrella · Power BI · DAX · Power Query · calidad de datos · GitHub Actions · CI/CD · datos abiertos · SECOP · contratación pública · riesgo · auditoría · cumplimiento.

---

## Mensajes listos

**Titular de LinkedIn**
> Analista de datos de riesgo | SQL · dbt · Power BI | Convierto datos abiertos en alertas explicables para auditoría y cumplimiento

**Viñeta para el CV** (las cifras se llenan al terminar)
> Construí un radar de contratación pública sobre [N] contratos de SECOP II del Atlántico y el Caribe: extracción en Python, modelo en estrella en DuckDB/dbt con [N] pruebas de calidad, [N] indicadores y [N] reglas de alerta explicables, y tablero Power BI con actualización semanal automática.

**Estructura del post de lanzamiento**
1. Gancho: un hallazgo no obvio (por ejemplo, lo que esconde el 84% de contratación directa).
2. La pregunta que responde el proyecto.
3. Cómo se construyó, con una imagen de la arquitectura.
4. Tres hallazgos, con el lenguaje del glosario.
5. Qué aprendiste.
6. El aviso de uso responsable.
7. Enlace al repositorio.

**"¿Encontraste corrupción?"**
> No, y el radar no está diseñado para eso. Encontré contratos con combinaciones de patrones atípicos, por ejemplo un único oferente más una adición cercana al tope legal, que en auditoría justificarían revisar el expediente primero. Muchos tienen una explicación legítima o son errores de captura. Por eso validé una muestra a mano y documenté cuántos confirmaban el patrón.

**"¿Por qué DuckDB y no una base de datos de verdad?"**
> DuckDB es una base analítica columnar que corre dentro del proceso, sin servidor: ideal para cientos de miles o millones de filas en un portátil o en un runner de CI. Si hubiera muchos usuarios escribiendo a la vez usaría PostgreSQL; para escala nacional con muchos usuarios, un warehouse en la nube. Está documentado en el ADR-001.

**"¿Qué harías distinto con más tiempo?"**
> Carga incremental para la cobertura nacional, SECOP I para los años anteriores a la adopción de SECOP II, resolución de entidades de proveedores y un modelo no supervisado validado contra las reglas.

---

## Uso responsable y límites

- Las alertas son señales para priorizar una revisión. No son prueba ni indicio de irregularidad.
- Muchas alertas tienen causas legítimas: régimen especial, causales legales de contratación directa, mercados con pocos oferentes.
- Los errores de la fuente se miden y se reportan; no se corrigen en silencio.
- Las personas naturales aparecen seudonimizadas. Cuentas bancarias, representantes legales y supervisores nunca se descargan.
- Fuente: Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co, licencia CC BY-SA 4.0. Los datos derivados se publican con la misma licencia y atribución.
