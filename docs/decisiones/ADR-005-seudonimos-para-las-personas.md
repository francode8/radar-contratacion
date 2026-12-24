# ADR-005: Seudónimos para las personas, y el nombre solo de empresas sin ninguna duda

- **Estado:** Aceptada
- **Fecha:** 2026-12-22
- **Fase:** F5

## Contexto

El radar publica sus tablas, y casi todos los contratistas del Atlántico son personas. Sus nombres y documentos ya son públicos en SECOP II, pero repetirlos en un archivo descargable serviría para buscar a alguien por su nombre, y ese no es el fin del proyecto. A la vez, hay que distinguir a un proveedor de otro: sin eso no se puede medir cuánto contrata una entidad con el mismo.

Hechos medidos en la foto del 22-dic-2026, con 193.681 contratos:

- **El registro de proveedores no dice quién es una persona.** En 23.382 contratos llama de otra forma a un proveedor que no se identificó con un NIT. 20.522 son del tipo «Otro» con cédula. Hay cédulas hasta en «Sociedad Anónima Abierta colombiana» (653).
- **Un NIT tampoco basta.** Una persona puede tener el suyo: es su cédula.
- **2.943 contratos no tienen a su proveedor en el registro.**
- **Los consorcios y las uniones temporales suelen llevar nombres de personas,** y las empresas unipersonales, el de su dueño.
- **Un mismo documento aparece con tipos distintos.** 64 documentos (277 contratos) salen, por ejemplo, como cédula y como NIT.

## Opciones consideradas

**A quién se le muestra el nombre**

1. **A nadie.** Es lo más seguro, pero ninguna empresa se podría reconocer en el tablero.
2. **A quien el registro no llame «Persona Natural».** Es lo que preveía el diseño. Mostraría el nombre en esos 23.382 contratos.
3. **Solo a empresas sin ninguna duda.** Protege de más: 1.150 proveedores con NIT de empresa quedan sin nombre (3.953 contratos, 36 % del valor).

**Cómo se hace la clave**

1. **Un hash del documento, sin sal.** No protege. Un computador portátil calcula tres millones por segundo: en unos minutos recorre todas las cédulas de diez dígitos y encuentra a cada persona.
2. **Un código al azar por proveedor.** Exige guardar una tabla con cada documento y su código, y llevarla a cada equipo que corra el proceso: otro archivo con datos personales que cuidar.
3. **Un hash con una sal secreta.** Solo hay que cuidar un dato, la sal, y da siempre la misma clave.

## Decisión

**El nombre sale solo si se cumplen las cuatro condiciones en todos los contratos del proveedor:**

1. su tipo de empresa está en la lista de 23 tipos permitidos ([`mapa_tipos_empresa`](../../transform/seeds/mapa_tipos_empresa.csv)). Si el registro trae su código con dos tipos distintos, no cuenta ninguno;
2. su documento es un NIT de empresa: nueve dígitos que empiezan por 8 o 9;
3. la fuente dice que no es un grupo, como un consorcio;
4. su nombre no da dudas:
   - no dice que es un consorcio o una unión temporal, aunque la fuente diga otra cosa;
   - no trae un correo ni un número de seis dígitos o más, aunque tenga signos o espacios en medio;
   - no parece el de una persona. Lo parece si dos o más de sus palabras las llevan personas de la foto y ninguna es de empresa: una que usan más de tres empresas por cada persona, como «S.A.S.»;
   - no es igual al de alguien protegido, ni lleva dentro su nombre completo, como «Ferretería Nombre Apellido», aunque le falte el espacio que los separa.

La cuarta protege a 51 proveedores que cumplen las otras tres (211 contratos).

Lo muestran 4.059 proveedores, con el 10 % de los contratos y el 47 % del valor. Los demás aparecen con una etiqueta, como «Persona natural · 3F9A1C2B7D» o «Sin clasificar · …» si no se sabe qué son.

**La clave** (`proveedor_key`) son los primeros 32 caracteres de `sha256(sal + documento)`. No incluye el tipo, para que la misma persona no quede dos veces. Sin un documento válido se usa el código de SECOP II.

**La sal** tiene 32 caracteres o más y nunca se escribe:

- llega a DuckDB en una variable de la sesión ([`radar.sal`](../../src/radar/sal.py)). Con `env_var()` en un modelo, dbt la dejaría en `target/`;
- sin ella, dbt no construye nada;
- vive en tres lugares: el gestor de contraseñas de quien mantiene el proyecto, su `.env` y, desde la F6, un *secret* de GitHub Actions. Las pruebas y el CI usan una inventada.

**Una última revisión antes de publicar.** `make export` mira cada celda de texto de los Parquet, y no exporta nada si alguna:

- es igual al nombre de alguien protegido, o lleva dentro su documento o su nombre completo, aunque cambien los signos, los espacios o las tildes, o esté pegado a otra palabra;
- trae un correo o un número de seis dígitos o más;
- no tiene la forma de su columna, donde solo cabe una clave, un identificador, un código, un estado conocido o un enlace de SECOP II.

Lo que es público, como el nombre de una clase UNSPSC o el de una entidad, solo se acepta en su propia columna.

La etiqueta de un protegido también. Solo se acepta en `proveedor_nombre_publico`, y solo si es un tipo de proveedor y los diez primeros caracteres de su clave, en mayúsculas. Si no salen de su clave, podrían ser las diez cifras de una cédula.

## Consecuencias

- **Un seudónimo no es anónimo.** Con `id_contrato` o el enlace del contrato, cualquiera abre SECOP II y ve el nombre. Lo que se evita es que estos archivos sirvan para buscar a una persona o para sacar la lista de sus contratos a partir de su nombre o su cédula.
- **La concentración se calcula igual,** porque los protegidos conservan su clave.
- **Una empresa que se registró mal queda sin nombre.** Se corrige en la fuente, no aquí. Mostrar un nombre después es fácil; retirarlo de un archivo que ya se descargó, imposible.
- **Un tipo de empresa nuevo queda protegido** y avisa (`proveedores_tipo_conocido`).
- **Una razón social puede incluir el nombre del dueño,** como «Nombre Apellido S.A.S.». Si ese nombre es el de un proveedor protegido, la empresa también se protege: son 28, con 116 contratos y el 1 % del valor. Si no lo es, no hay cómo saber que es el de una persona, y se muestra.
- **Riesgo que queda:** la regla que reconoce el nombre de una persona no es infalible. Probada con las personas de la foto, reconoce el 97 % de los nombres. Se le escapan los que solo tienen una palabra conocida y los que traen una de empresa. Una empresa inscrita solo con un nombre así todavía lo mostraría.
- **Si la sal se pierde o cambia,** cambian todas las claves, y una semana ya no se puede comparar con la anterior. Desde la F6, la actualización semanal compara las claves con las del release anterior, y no publica si cambió más del 1 % ([ADR-006](ADR-006-publicacion-semanal.md)).
- **Si la sal se filtra,** las claves publicadas se pueden deshacer. Habría que retirar los archivos publicados, crear otra sal y volver a publicar.

## Cuándo se reconsideraría

- Si hiciera falta el nombre de una empresa protegida: se revisa su caso y se amplía la regla, nunca con una excepción a mano.
- Si la fuente publicara un tipo de persona confiable.
- Si una norma o la propia fuente dejaran de publicar los nombres.
