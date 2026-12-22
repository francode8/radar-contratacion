-- Adiciones de la foto más reciente: una fila por evento de modificación de un contrato. La fuente
-- publica la hora en UTC; aquí queda en hora de Colombia.
with fuente as (
    {{ ultima_foto('adiciones') }}
)

select
    {{ texto('identificador') }} as identificador,
    {{ texto('id_contrato') }} as id_contrato,
    {{ texto('tipo') }} as tipo,
    {{ fecha_utc('fecharegistro') }} as fecha_registro,
    cast(fecha_extraccion as date) as fecha_extraccion
from fuente
