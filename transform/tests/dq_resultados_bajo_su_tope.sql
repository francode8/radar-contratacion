-- Un problema conocido no detiene el build, pero si de pronto afecta a muchos más registros, algo
-- cambió en la fuente y no se debe publicar. Devuelve las reglas que pasan su tope. Con menos de
-- 1.000 registros un porcentaje no dice nada, y no se revisa.
select
    regla,
    registros,
    total,
    tope_porcentaje
from {{ ref('dq_resultados') }}
where
    total >= 1000
    and 100.0 * registros / total > tope_porcentaje
