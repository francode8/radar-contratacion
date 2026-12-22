-- El proceso del que salió cada contrato: una fila por contrato, también si no tiene proceso.
-- Un portafolio puede tener varios procesos (uno cancelado y otro seleccionado, por ejemplo). El
-- del contrato es el que comparte su aviso. Si ninguno lo comparte y el portafolio tiene un solo
-- proceso, es ese. Lo demás queda «ambiguo» o «sin proceso», y no se une a nada.
with contratos as (
    select
        id_contrato,
        id_del_portafolio,
        aviso
    from {{ ref('stg_secop__contratos') }}
),

procesos as (
    select
        id_del_proceso,
        id_del_portafolio,
        aviso
    from {{ ref('stg_secop__procesos') }}
),

candidatos as (
    select
        contratos.id_contrato,
        count(*) as en_el_portafolio,
        -- Dos URL sin aviso no son iguales: con un nulo la comparación no es verdadera.
        count(*) filter (contratos.aviso = procesos.aviso) as con_el_aviso,
        min(procesos.id_del_proceso) filter (contratos.aviso = procesos.aviso) as proceso_del_aviso,
        min(procesos.id_del_proceso) as proceso_unico
    from contratos
    inner join procesos
        on contratos.id_del_portafolio = procesos.id_del_portafolio
    group by contratos.id_contrato
),

resueltos as (
    select
        contratos.id_contrato,
        candidatos.proceso_del_aviso,
        candidatos.proceso_unico,
        case
            when candidatos.id_contrato is null then 'sin proceso'
            when candidatos.con_el_aviso = 1 then 'por aviso'
            when candidatos.con_el_aviso = 0 and candidatos.en_el_portafolio = 1
                then 'por proceso único'
            else 'ambiguo'
        end as cruce
    from contratos
    left join candidatos
        on contratos.id_contrato = candidatos.id_contrato
)

select
    id_contrato,
    case cruce
        when 'por aviso' then proceso_del_aviso
        when 'por proceso único' then proceso_unico
    end as id_del_proceso,
    cruce
from resueltos
