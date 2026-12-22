"""Pruebas de las guardas con las expresiones que usa pre-commit."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[1]
ENV_EXAMPLE = RAIZ / ".env.example"
CONFIG = yaml.safe_load((RAIZ / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
HOOKS = {
    hook["id"]: hook
    for repo in CONFIG["repos"]
    if repo["repo"] == "local"
    for hook in repo["hooks"]
}
VALOR = "a1B2" * 6 + "z"


def _pygrep(identificador: str) -> re.Pattern[bytes]:
    hook = HOOKS[identificador]
    assert hook["language"] == "pygrep"
    return re.compile(hook["entry"].encode())


@pytest.mark.parametrize(
    "nombre, valor",
    [
        pytest.param("SOCRATA_APP_TOKEN", VALOR, id="socrata"),
        pytest.param("SAL_SEUDONIMOS", "a1b2" * 16, id="sal"),
    ],
)
@pytest.mark.parametrize(
    "plantilla",
    [
        pytest.param("{nombre}={valor}", id="asignacion"),
        pytest.param("export {nombre}={valor}", id="export"),
        pytest.param('{nombre}="{valor}"', id="comillas-dobles"),
        pytest.param("{nombre} = '{valor}'", id="comillas-simples"),
        pytest.param("{nombre} = {valor}", id="espacios-sin-comillas"),
        pytest.param("{nombre}: {valor}", id="yaml"),
        pytest.param('"{nombre}": "{valor}"', id="json"),
    ],
)
def test_bloquea_secretos_literales(nombre: str, valor: str, plantilla: str) -> None:
    linea = plantilla.format(nombre=nombre, valor=valor)
    assert _pygrep("secretos-del-proyecto").search(linea.encode())


def test_no_confunde_relleno_base64_con_otra_variable_vacia() -> None:
    valor = "AB12" * 5 + "AAA="
    assert _pygrep("secretos-del-proyecto").search(f"SOCRATA_APP_TOKEN = {valor}".encode())


@pytest.mark.parametrize("nombre", ["SOCRATA_APP_TOKEN", "SAL_SEUDONIMOS"])
@pytest.mark.parametrize(
    "plantilla",
    [
        pytest.param("NOMBRE=", id="vacio"),
        pytest.param("NOMBRE=  OTRA=", id="dos-vacias"),
        pytest.param("NOMBRE: ${{ secrets.NOMBRE }}", id="github-actions"),
        pytest.param("NOMBRE=$NOMBRE", id="referencia"),
        pytest.param('os.environ["NOMBRE"]', id="environ"),
        pytest.param('os.getenv("NOMBRE", "")', id="getenv"),
        pytest.param("gh secret set NOMBRE", id="gh"),
        pytest.param("`NOMBRE=`", id="markdown"),
        pytest.param("NOMBRE=<tu-token>", id="marcador"),
        pytest.param('NOMBRE: str = os.environ["NOMBRE"]', id="anotacion"),
    ],
)
def test_permite_variables_sin_literal(nombre: str, plantilla: str) -> None:
    otra = "SAL_SEUDONIMOS" if nombre == "SOCRATA_APP_TOKEN" else "SOCRATA_APP_TOKEN"
    linea = plantilla.replace("NOMBRE", nombre).replace("OTRA", otra)
    assert not _pygrep("secretos-del-proyecto").search(linea.encode())


@pytest.mark.parametrize(
    "linea, bloquea",
    [
        pytest.param(f"X-App-Token: {VALOR}", True, id="encabezado"),
        pytest.param(f"-H 'X-App-Token: {VALOR}'", True, id="curl"),
        pytest.param(f'"x-app-token": "{VALOR}"', True, id="encabezado-json"),
        pytest.param(f"?$$app_token={VALOR}", True, id="parametro"),
        pytest.param('{"X-App-Token": token}', False, id="variable"),
        pytest.param('{"X-App-Token": configuracion.token_socrata}', False, id="atributo"),
        pytest.param("encabezado `X-App-Token`", False, id="documentacion"),
    ],
)
def test_token_en_peticiones(linea: str, bloquea: bool) -> None:
    assert bool(_pygrep("secretos-del-proyecto").search(linea.encode())) == bloquea


def test_env_example_del_repo_no_tiene_valores() -> None:
    archivos = HOOKS["env-example-sin-valores"]["files"]
    assert re.search(archivos, ".env.example")
    assert not re.search(archivos, "otra/.env.example")
    patron = _pygrep("env-example-sin-valores")
    with ENV_EXAMPLE.open("rb") as archivo:
        assert not any(patron.search(linea) for linea in archivo)
    assert patron.search(f"SOCRATA_APP_TOKEN={VALOR}".encode())


@pytest.mark.parametrize(
    "linea, bloquea",
    [
        pytest.param("OTRA=   ", False, id="espacios"),
        pytest.param('OTRA=""', False, id="dobles-vacias"),
        pytest.param("OTRA=''", False, id="simples-vacias"),
        pytest.param("OTRA= # comentario", False, id="comentario"),
        pytest.param("OTRA = '' # comentario", False, id="vacia-con-comentario"),
        pytest.param("# OTRA=x", False, id="comentada"),
        pytest.param("OTRA=x", True, id="valor-corto"),
        pytest.param('OTRA="#"', True, id="numeral-entre-comillas"),
        pytest.param("export OTRA = ' '", True, id="espacio-entre-comillas"),
        pytest.param("OTRA=$OTRA", True, id="referencia"),
    ],
)
def test_valores_de_env_example(linea: str, bloquea: bool) -> None:
    assert bool(_pygrep("env-example-sin-valores").search(linea.encode())) == bloquea


def test_toda_variable_de_env_example_esta_protegida() -> None:
    texto = ENV_EXAMPLE.read_text(encoding="utf-8")
    variables = re.findall(r"^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=", texto, re.MULTILINE)
    assert variables
    patron = _pygrep("secretos-del-proyecto")
    for variable in variables:
        assert patron.search(f"{variable}={VALOR}".encode()), variable


@pytest.mark.parametrize(
    "ruta, bloquea",
    [
        ("radar.duckdb", True),
        ("data/warehouse/radar.duckdb", True),
        ("radar.duckdb.wal", True),
        ("radar.duckdb.bak", True),
        ("radar.duckdb.tmp/duckdb_temp_storage_DEFAULT-0.tmp", True),
        ("export.PARQUET", True),
        ("data/raw/contratos.parquet", True),
        ("informe.PBIX", True),
        ("Radar.SemanticModel/.pbi/cache.abf", True),
        ("data/raw/_manifiesto.json", True),
        ("_manifiesto.json", True),
        ("otra carpeta/contratos/_manifiesto.json", True),
        ("otro_manifiesto.json", False),
        ("data/README.md", False),
        ("config/alcance.yml", False),
        ("docs/bitacora.md", False),
        ("powerbi/Radar.SemanticModel/definition/model.tmdl", False),
        ("src/radar/alcance.py", False),
        ("uv.lock", False),
        (".env.example", False),
    ],
)
def test_sin_archivos_de_datos(ruta: str, bloquea: bool) -> None:
    hook = HOOKS["sin-archivos-de-datos"]
    assert hook["language"] == "fail"
    assert bool(re.search(hook["files"], ruta)) == bloquea


@pytest.mark.parametrize(
    "ruta, ignorada",
    [
        (".env", True),
        ("radar.duckdb.bak", True),
        ("radar.duckdb.tmp/x.tmp", True),
        ("data/raw/x.parquet", True),
        ("informe.pbix", True),
        ("Radar.SemanticModel/.pbi/cache.abf", True),
        ("transform/target/manifest.json", True),
        ("transform/logs/dbt.log", True),
        ("data/warehouse/radar.duckdb", True),
        ("data/export/mart_contratos_mensual.parquet", True),
        ("data/prueba/raw/contratos/_manifiesto.json", True),
        ("_manifiesto.json", True),
        ("otra carpeta/contratos/_manifiesto.json", True),
        # Con --raw u otra salida, los temporales pueden quedar fuera de data/.
        (".anterior-x/contratos/archivo", True),
        ("otra carpeta/.anterior-x/contratos/archivo", True),
        (".temporal-x/contratos.csv", True),
        ("otra carpeta/.temporal-x/foto.duckdb", True),
        ("algo.parquet.parcial", True),
        ("data/README.md", False),
        (".env.example", False),
        ("transform/profiles.yml", False),
        ("transform/models/marts/mart_contratos_mensual.sql", False),
    ],
)
def test_gitignore(ruta: str, ignorada: bool) -> None:
    if not shutil.which("git"):
        pytest.skip("Git no está disponible")
    resultado = subprocess.run(["git", "check-ignore", "-q", "--no-index", ruta], cwd=RAIZ)
    assert resultado.returncode == (0 if ignorada else 1)
