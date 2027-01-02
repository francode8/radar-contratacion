// Lee cada consulta de Power Query con el lector de Microsoft y dice cuál está mal escrita. Solo
// mira cómo está escrita: lo que trae se sabe con Power BI abierto.
//
// Uso: node powerbi/herramientas/consultas.cjs <consultas.json>
const fs = require("node:fs");
const { DefaultSettings, TaskUtils } = require("@microsoft/powerquery-parser");

async function main() {
  const consultas = Object.entries(JSON.parse(fs.readFileSync(process.argv[2], "utf8")));
  let problemas = 0;
  for (const [nombre, texto] of consultas) {
    const lectura = await TaskUtils.tryLexParse(DefaultSettings, texto);
    if (TaskUtils.isError(lectura)) {
      problemas += 1;
      console.error(`${nombre}: ${lectura.error.message}`);
    }
  }
  console.log(`Consultas: ${consultas.length}. Problemas: ${problemas}.`);
  process.exitCode = problemas === 0 ? 0 : 1;
}

main();
