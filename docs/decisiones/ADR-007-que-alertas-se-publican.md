# ADR-007: Las alertas se listan solo si el contrato es con una empresa, y solo después de comprobar una muestra

- **Estado:** Aceptada
- **Fecha:** 2026-12-23
- **Fase:** F8

## Contexto

Las [reglas](../alertas.md) dejan 1.272 contratos en prioridad Alta. Publicar una alerta no es lo mismo que publicar un contrato: aunque diga que no prueba nada, al lado de un nombre pesa.

Los hechos que condicionan la decisión, con la foto del 22-dic-2026:

- **El enlace lleva al nombre.** Las personas salen con un seudónimo ([ADR-005](ADR-005-seudonimos-para-las-personas.md)), pero con el identificador del contrato cualquiera las encuentra en SECOP II.
- **Nueve de cada diez contratos firmados son con un proveedor protegido:** 173.101 de 191.548. 10.573 tienen alguna alerta, y 263 quedan en Alta: 82 de personas, 89 de consorcios y uniones temporales, y 92 de proveedores sin clasificar.
- **Un vacío también habla.** Si la prioridad faltara solo en los contratos protegidos que tienen una alerta, el vacío diría cuáles son.
- **Una cifra por entidad también.** Las Altas de las empresas se ven una por una. Con una resta se sabe cuántas de las demás son de protegidos y, si hay un solo contrato, de quién.
- **Que pasen todas las pruebas no quiere decir que los datos estén bien.** Las pruebas comparan el cálculo con los datos, y no los datos con el expediente.
- **Lo que alguien ya descargó no se puede recuperar** ([ADR-006](ADR-006-publicacion-semanal.md)).

## Opciones consideradas

**Qué alertas se listan**

1. **Todas.** Es lo más completo. Pone una alerta al lado de miles de personas que se encuentran con un clic.
2. **Ninguna, solo cifras por entidad.** Nadie queda señalado, pero tampoco se sabe por dónde empezar a revisar, que es la pregunta del proyecto.
3. **Solo las de empresas cuyo nombre ya se publica.** Son 1.009 de las 1.272 Altas. Las otras 263 suman dos tercios del valor en Alta, y no salen en la lista.

**Qué dice un contrato que no se lista**

1. **Nada, si tiene una alerta.** El vacío lo señala.
2. **Lo mismo para todos los protegidos,** tengan alertas o no.

**Cuándo empiezan a salir**

1. **Con la primera corrida,** y se validan después.
2. **Después de comprobar una muestra a mano,** con un criterio escrito antes de mirar.

## Decisión

**Se listan las alertas de los contratos con empresas que muestran su nombre.** Van en `fct_alertas`, y su puntaje y su prioridad, en `fct_contratos`.

**Los demás contratos firmados dicen «Solo en cifras»,** tengan alertas o no. No traen el puntaje ni cuántas reglas se evaluaron: a veces R01 solo se puede evaluar cuando ya pasó el umbral, y una regla de más diría que hay una alerta.

**Las cifras de cada entidad los cuentan a todos** ([I12](../indicadores.md#i12--exposición-a-alertas)), salvo donde casi señalan a alguien. La casilla dice «Por privacidad», sin totales, si tiene de uno a cuatro contratos con protegidos o si más de la mitad de los suyos está en Alta. No hay una cifra en pesos: al restar, daría el valor exacto de un contrato.

**Una alerta solo dice una de nueve frases,** una por regla. Lo único que cambia son los números, y `make export` no deja salir otra cosa.

**Nada sale antes de validar.** Una persona compara en SECOP II 80 contratos, 40 en Alta y 40 sin alerta, sin saber cuál es cuál. Se publica si 9 de cada 10 Altas que se puedan comprobar muestran allí los mismos datos. Si no, se corrige la causa y se revisa otra ronda. Lo exige una prueba, `test_no_se_publica_sin_validar`, y el resultado está en la [validación de las alertas](../validacion_alertas.md).

**El aviso va donde van los datos:** en las notas de cada release, en el README y en cada página del tablero.

## Consecuencias

- **La lista no trae todo lo que merece una mirada.** 173.101 contratos dicen «Solo en cifras». Quien necesite revisarlos tiene el código y los datos.
- **No señalar no es ocultar.** Quien repita el cálculo llega a lo mismo. Lo que se decide es que este proyecto no lo publique.
- **194 de las 1.124 casillas de I12 se tapan.** Solo 10 tienen 30 contratos o más: las otras tampoco mostrarían su valor.
- **Validar no es confirmar una irregularidad.** Que SECOP II diga lo mismo prueba que la alerta describe bien el contrato, y nada más.
- **Riesgo que queda:** en una casilla con cinco protegidos o más, taparla dice que más de la mitad de los suyos está en Alta. Hoy no pasa en ninguna.

## Cuándo se reconsideraría

- Si hiciera falta listar los consorcios, que no son una persona. Agregarlos es fácil; retirar un nombre ya descargado, imposible.
- Si una versión nueva de una regla cambia lo que mira: se comprueba otra ronda antes de publicarla.
- Si quien aparece en una alerta muestra que está mal: se corrige la regla, y no solo ese contrato.
