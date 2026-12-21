# Consultas de exploración (F1)

Estas consultas perfilan la muestra de la F1: los contratos de Atlántico firmados en 2025, con sus
procesos, adiciones, modificaciones y proveedores. Responden *¿qué trae la fuente y qué tan
confiable es?* antes de modelar nada. Las conclusiones están en
[`docs/perfilamiento.md`](../../docs/perfilamiento.md).

## Cómo correrlas

```bash
make muestra   # descarga la muestra a data/exploracion/muestra.duckdb (unos 9 minutos sin token)
make perfil    # corre estos archivos y deja un .md por archivo en data/exploracion/resultados/
```

## Cómo están escritas

- Los archivos corren en orden (`00`, `01`…) sobre una misma conexión. `00_tipos.sql` crea las
  vistas tipadas (`contratos`, `procesos`, `adiciones`, `modificaciones`, `proveedores`) que usan
  los demás.
- Cada consulta empieza con una línea `-- consulta: <título>`, y ese título encabeza su resultado.
  Lo que va antes de la primera marca es el encabezado del archivo.
- Las tablas `*_raw` guardan el texto tal como llegó de la API. Las vistas le asignan el tipo con
  las macros de `00_tipos.sql` (`texto`, `monto`, `fecha`, `entero`), y lo que no convierte queda
  nulo y se cuenta.
- Las reglas que usan varios archivos se definen una sola vez en `00_tipos.sql`, para que dos
  consultas no cuenten lo mismo de formas distintas: `relleno(x)`, `documento_valido(tipo, doc)`,
  `aviso(url)` y la vista `contrato_proceso`, que une cada contrato a su proceso por portafolio y
  aviso.
- La muestra se abre en solo lectura y todo lo que se crea es `TEMP`: perfilar nunca la modifica.

| Archivo | Qué responde |
|---|---|
| `00_tipos.sql` | Vistas tipadas, reglas compartidas, cruce contrato → proceso y cuántos valores no convierten a su tipo |
| `01_volumen.sql` | Filas por tabla, contratos por mes, entidades y proveedores distintos |
| `02_nulos.sql` | Por columna: % nulo, % vacío y % de relleno («No Definido», «No Provisto», «Sin Descripción») |
| `03_claves.sql` | Si cada clave es única, y cuáles se repiten |
| `04_dominios.sql` | Los valores de las columnas categóricas y su frecuencia |
| `05_rangos.sql` | Percentiles del valor, valores extremos, fechas fuera de rango, días adicionados |
| `06_cruces.sql` | Qué llave une cada par de tablas y cuánto cubre |
| `07_preguntas.sql` | Las preguntas abiertas sobre la fuente: valores, zona horaria, prórrogas, ofertas |
| `08_directa.sql` | Cuánto pesa la contratación directa y de qué está hecha |
| `09_calidad.sql` | Las reglas de calidad Q01–Q06 y los problemas nuevos |
| `10_validacion_manual.sql` | Los 10 contratos que se validan a mano en SECOP II |

## Privacidad

Los resultados pueden traer datos personales: muchos proveedores son personas naturales. Por eso
quedan en `data/`, que git ignora, y nunca se copian a la documentación. Las consultas no muestran
el nombre ni el documento del proveedor. Cuando hace falta ver la forma de un documento, se
enmascara: los dígitos se cambian por `9` y las letras por `a`.

## Explorar por tu cuenta

Con la CLI de DuckDB, si la tienes instalada:

```bash
duckdb -readonly data/exploracion/muestra.duckdb
```

Dentro, `.read sql/exploracion/00_tipos.sql` crea las vistas tipadas. Desde ahí puedes escribir
tus propias consultas, por ejemplo `SELECT modalidad_de_contratacion, count(*) FROM contratos
GROUP BY ALL;`.
