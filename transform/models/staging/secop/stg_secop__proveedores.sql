-- Proveedores de la foto más reciente: una fila por proveedor. Si la fuente repite un código, queda
-- su primer registro, porque fecha_creacion es la fecha del primer registro. Es la única tabla del
-- staging que quita filas: las cuenta la regla N03 de dq_resultados.
with fuente as (
    {{ ultima_foto('proveedores') }}
),

limpios as (
    select
        {{ texto('codigo') }} as codigo_proveedor,
        {{ texto('departamento') }} as departamento,
        {{ texto('tipo_empresa') }} as tipo_empresa,
        {{ si_no('espyme') }} as es_pyme,
        -- La fuente la publica en UTC: pasa a hora de Colombia (docs/diccionario_datos.md).
        {{ fecha_utc('fecha_creacion') }} as fecha_creacion,
        cast(fecha_extraccion as date) as fecha_extraccion
    from fuente
)

select
    *,
    -- Las filas que se quitan pueden decir otra cosa: importa para saber a quién se protege.
    count(*) over (partition by codigo_proveedor)
    > count(*) over (partition by codigo_proveedor, tipo_empresa) as tipo_contradictorio
from limpios
-- Las demás columnas solo desempatan: el resultado no depende del orden de las filas.
qualify
    row_number() over (
        partition by codigo_proveedor
        order by fecha_creacion nulls last, departamento, tipo_empresa, es_pyme
    ) = 1
