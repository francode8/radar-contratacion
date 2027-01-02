-- Las reglas de alerta, con sus pesos y sus umbrales: una fila por versión de cada una. Es el seed
-- reglas_alerta con su clave.
select
    regla || '-' || version as regla_key,
    regla,
    version,
    vigente,
    nombre,
    familia,
    peso,
    umbral,
    segundo_umbral,
    unidad,
    descripcion,
    fuente,
    fuente_url
from {{ ref('reglas_alerta') }}
