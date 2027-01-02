// Baja de Microsoft los esquemas del formato PBIR, con todo lo que citan, y los escribe en el
// registro en base64: desde donde se arma el tablero, developer.microsoft.com no se alcanza.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

const RAIZ = "https://developer.microsoft.com/json-schemas/fabric/";
const ESPEJO = "https://api.github.com/repos/microsoft/json-schemas/contents/fabric/";
const FAMILIAS = [
  "pbip/pbipProperties", "gitIntegration/platformProperties",
  "item/report/definitionProperties", "item/semanticModel/definitionProperties",
  ...["versionMetadata", "pagesMetadata", "page", "report", "visualContainer", "visualContainerMobileState",
    "bookmark", "bookmarksMetadata", "reportExtension"].map((f) => `item/report/definition/${f}`),
];
const carpeta = mkdtempSync(join(tmpdir(), "esquemas-"));
const vistos = new Set();

async function bajar(url) {
  url = url.split("#")[0];
  if (vistos.has(url) || !url.startsWith(RAIZ)) return;
  vistos.add(url);
  const respuesta = await fetch(url);
  if (!respuesta.ok) return console.log(`no: ${respuesta.status} ${url}`);
  const texto = await respuesta.text();
  const archivo = join(carpeta, url.slice(RAIZ.length));
  mkdirSync(dirname(archivo), { recursive: true });
  writeFileSync(archivo, texto);
  for (const [, cita] of texto.matchAll(/"\$ref"\s*:\s*"([^"#][^"]*)"/g)) await bajar(new URL(cita, url).href);
}

const numero = (v) => v.split(".").map(Number).reduce((a, n) => a * 1000 + n, 0);
for (const familia of FAMILIAS) {
  const lista = await fetch(ESPEJO + familia, { headers: { "User-Agent": "radar" } });
  const versiones = lista.ok
    ? (await lista.json()).filter((e) => /^\d+\.\d+\.\d+$/.test(e.name)).map((e) => e.name).sort((a, b) => numero(a) - numero(b))
    : [];
  console.log(`${familia}: ${versiones.join(" ") || `sin lista (${lista.status})`}`);
  for (const version of new Set([versiones.at(-1) ?? "1.0.0", "2.0.0"])) await bajar(`${RAIZ}${familia}/${version}/schema.json`);
}
console.log(`${vistos.size} archivos`);
const comprimido = execFileSync("tar", ["-cJf", "-", "-C", carpeta, "."], { maxBuffer: 2 ** 28 }).toString("base64");
console.log("::group::esquemas\n<<<esquemas.tar.xz");
for (let i = 0; i < comprimido.length; i += 4000) console.log(comprimido.slice(i, i + 4000));
console.log(">>>esquemas.tar.xz\n::endgroup::");
