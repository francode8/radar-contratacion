-- Modificaciones de la foto más reciente: una fila por versión de un contrato. La fuente publica
-- las horas en UTC y aquí quedan en hora de Colombia, salvo fecha_de_carga: es del proceso de carga
-- y su zona horaria no se verificó (docs/diccionario_datos.md).
with fuente as (
    {{ ultima_foto('modificaciones') }}
)

select
    {{ texto('identificador') }} as identificador,
    {{ texto('identificador_modificacion') }} as identificador_modificacion,
    {{ texto('id_contrato') }} as id_contrato,
    {{ texto('estado_modificacion') }} as estado_modificacion,
    {{ entero('version_anterior_del_contrato') }} as version_anterior_del_contrato,
    {{ entero('numero_version') }} as numero_version,

    -- Fechas
    {{ fecha_utc('fecha_de_aprobacion') }} as fecha_de_aprobacion,
    {{ fecha_utc('fecha_creacion') }} as fecha_creacion,
    {{ fecha_utc('fecha_version') }} as fecha_version,
    {{ fecha('fecha_de_carga') }} as fecha_de_carga,

    -- Cómo queda el contrato en esta versión
    {{ fecha_utc('fecha_inicio_contrato') }} as fecha_inicio_contrato,
    {{ fecha_utc('fecha_fin_contrato') }} as fecha_fin_contrato,
    {{ entero('dias_extendidos') }} as dias_extendidos,
    {{ monto('valor_modificacion', precision=24) }} as valor_modificacion,

    cast(fecha_extraccion as date) as fecha_extraccion
from fuente
