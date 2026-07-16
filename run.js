// run.js — corre TODO el pipeline en un solo comando, en cualquier sistema
// operativo: extract -> transform -> classify -> aggregate -> indicadores ->
// build_deck. Node ya es una dependencia del repo (para el deck), así que
// este script evita duplicar lógica en un .sh para Mac/Linux y un .ps1 para
// Windows — la misma orquestación sirve para los tres.
//
// Uso:
//   node run.js input/tu_archivo.xlsx
//   npm run pipeline -- input/tu_archivo.xlsx

const { spawnSync } = require("child_process");
const path = require("path");
const fs = require("fs");

const ROOT = __dirname;
const ES_WINDOWS = process.platform === "win32";
const PYTHON = ES_WINDOWS
  ? path.join(ROOT, ".venv", "Scripts", "python.exe")
  : path.join(ROOT, ".venv", "bin", "python3");

function verificarSetup() {
  if (!fs.existsSync(PYTHON)) {
    console.error(
      `\n❌ No encontré el entorno virtual de Python en:\n   ${PYTHON}\n\n` +
      `Creálo primero (una sola vez):\n` +
      (ES_WINDOWS ? `   python -m venv .venv\n` : `   python3 -m venv .venv\n`) +
      (ES_WINDOWS
        ? `   .venv\\Scripts\\python.exe -m pip install -r requirements.txt\n`
        : `   .venv/bin/python3 -m pip install -r requirements.txt\n`) +
      `\nVer README.md sección 2 (Setup) para más detalle.\n`
    );
    process.exit(1);
  }
  if (!fs.existsSync(path.join(ROOT, "node_modules", "pptxgenjs"))) {
    console.error(`\n❌ Faltan dependencias de Node. Corré primero:\n   npm install\n`);
    process.exit(1);
  }
}

function paso(numero, total, descripcion, comando, args) {
  console.log(`\n[${numero}/${total}] ${descripcion}`);
  console.log(`      $ ${path.basename(comando)} ${args.join(" ")}`);
  const resultado = spawnSync(comando, args, { stdio: "inherit", cwd: ROOT });
  if (resultado.status !== 0) {
    console.error(`\n❌ Falló el paso ${numero}/${total} (${descripcion}). Revisá el error de arriba.`);
    process.exit(resultado.status || 1);
  }
}

function main() {
  const inputPath = process.argv[2];
  if (!inputPath) {
    console.error(
      "\nUso: node run.js <ruta al archivo .xlsx o .csv de conversaciones>\n" +
      "Ejemplo: node run.js input/chats-updated.xlsx\n"
    );
    process.exit(1);
  }
  if (!fs.existsSync(path.resolve(ROOT, inputPath))) {
    console.error(`\n❌ No encontré el archivo de entrada: ${inputPath}`);
    process.exit(1);
  }

  verificarSetup();

  const pasos = [
    ["Cargando el archivo de origen", PYTHON, ["etl/01_extract.py", inputPath]],
    ["Agrupando mensajes en conversaciones", PYTHON, ["etl/02_transform.py"]],
    ["Clasificando (taxonomía + reglas de negocio)", PYTHON, ["etl/03_classify.py"]],
    ["Calculando indicadores (JSON chicos)", PYTHON, ["etl/04_aggregate.py"]],
    ["Armando el JSON de slides", PYTHON, ["etl/05_indicadores.py"]],
    ["Generando la presentación .pptx", "node", ["deck/build_deck.js"]],
    ["Generando el reporte .html", "node", ["deck/build_html.js"]],
  ];

  pasos.forEach(([descripcion, comando, args], i) => paso(i + 1, pasos.length, descripcion, comando, args));

  console.log(
    "\n✅ Listo. Tenés dos versiones del mismo resultado:\n" +
    "   - out/presentacion/deck_indicadores.pptx  (para PowerPoint/Keynote/Google Slides)\n" +
    "   - out/presentacion/reporte.html            (abrí con doble clic en cualquier navegador)\n" +
    "\n(Opcional) Para agregar hallazgos narrativos: pedile a tu agente de IA que\n" +
    "lea 06_insights_prompt.md y haga lo que dice, después volvé a correr\n" +
    "'node deck/build_deck.js' y 'node deck/build_html.js' (no hace falta repetir\n" +
    "todo el pipeline).\n"
  );
}

main();
