"""La sal de los seudónimos: cómo llega a DuckDB sin quedar escrita (ADR-005).

La clave de un proveedor sale de su documento. Una cédula tiene pocos dígitos: quien conozca la
fórmula puede calcular la clave de todas y dar con la persona. La sal es el dato secreto que lo
impide, y por eso no puede quedar en ningún archivo.

dbt guarda en ``target/`` el SQL que corre y el manifiesto que la F6 publicará. Si un modelo leyera
la sal con ``env_var()``, quedaría ahí. Aquí llega por fuera: ``transform/profiles.yml`` le pide a
dbt-duckdb que cargue ``Plugin``, y este la pone en una variable de la sesión de DuckDB. El SQL solo
dice ``getvariable('sal_seudonimos')`` (macro ``seudonimo``), y la variable se va con la sesión.

Uso: ``make sal`` (o ``python -m radar.sal``) dice si la sal está lista, sin mostrarla.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from dbt.adapters.duckdb.plugins import BasePlugin
from dbt_common.exceptions import DbtRuntimeError
from duckdb import DuckDBPyConnection

from radar.avisos import mostrar_error

VARIABLE = "SAL_SEUDONIMOS"
MINIMO = 32


def leer_sal(entorno: Mapping[str, str]) -> str:
    """La sal, sin espacios en los bordes. Falla si no hay una de al menos 32 caracteres.

    El error es de dbt para que salga en tres líneas, sin la traza de Python, y no dice el valor.
    """
    sal = entorno.get(VARIABLE, "").strip()
    if len(sal) < MINIMO:
        raise DbtRuntimeError(
            f"{VARIABLE} falta o tiene menos de {MINIMO} caracteres. Sin ella no se protegen los "
            "documentos de los proveedores. Los pasos para crearla están en .env.example."
        )
    return sal


class Plugin(BasePlugin):
    """dbt-duckdb exige que la clase se llame así."""

    def configure_cursor(self, cursor: DuckDBPyConnection) -> None:
        """Antes de cada consulta: en DuckDB cada cursor es otra sesión, sin las variables."""
        cursor.execute("SET VARIABLE sal_seudonimos = ?", [leer_sal(os.environ)])


def main() -> int:
    try:
        leer_sal(os.environ)
    except DbtRuntimeError as error:
        mostrar_error(error.msg)
        return 1
    print("La sal de los seudónimos está lista.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
