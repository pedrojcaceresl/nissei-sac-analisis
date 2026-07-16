// build_deck.js
// Ensambla el .pptx a partir de out/presentacion/indicadores_slides.json
// (generado por 05_indicadores.py). No recalcula nada ni inventa copy — cada
// slide del JSON ya trae tipo_slide/tipo_grafico/data/insight resueltos.
//
// Recorre el array de slides EN ORDEN y llama al render de render_engine.js
// que corresponda a cada tipo; pptxgenjs acumula todo en `pres` en memoria y
// recién al final se escribe el .pptx (una sola escritura, no una por slide).
//
// Uso: node build_deck.js
// Salida: out/presentacion/deck_indicadores.pptx

const pptxgen = require("pptxgenjs");
const fs = require("fs");
const path = require("path");
const {
  renderPortada, renderKpiChart, renderGraficoSolo, renderTablaGenerica, renderHallazgoUnico, TEMA,
} = require("./render_engine");

const ROOT = path.join(__dirname, ".."); // deck/ vive un nivel bajo la raíz del repo
const IN_PATH = path.join(ROOT, "out/presentacion/indicadores_slides.json");
const HALLAZGOS_PATH = path.join(ROOT, "out/presentacion/hallazgos.json"); // opcional — ver 06_insights_prompt.md
const OUT_PATH = path.join(ROOT, "out/presentacion/deck_indicadores.pptx");

function fmt(n) {
  return typeof n === "number" ? n.toLocaleString("es-PY") : String(n);
}

// -------- adaptadores: de "data" genérico (dict del JSON) al spec puntual
// que cada función de render_engine.js espera --------

function adaptarPortada(s) {
  const metricas = Object.entries(s.data).map(([k, v]) => `${fmt(v)} ${k.replace(/_/g, " ")}`);
  return { titulo: s.titulo, subtitulo: "Análisis de Atención al Cliente — WhatsApp/Instagram/Facebook", metricas };
}

function adaptarKpiRow(s) {
  const kpis = Object.entries(s.data)
    .filter(([, v]) => v !== null && v !== undefined)
    .map(([label, valor]) => ({ label, valor: fmt(valor) }));
  return { titulo: s.titulo, subtitulo: s.seccion, kpis, chart: null, insight: s.insight };
}

function etiqueta(k) {
  // las keys de los agregados son snake_case (vienen de columnas/taxonomía
  // Python) — para mostrar en el gráfico se pasan a texto legible, sin tocar
  // el dato en sí ni los JSON de origen.
  return k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

function adaptarGraficoSolo(s) {
  const datos = {};
  for (const [k, v] of Object.entries(s.data)) {
    if (typeof v === "number") datos[etiqueta(k)] = v;
  }
  return { titulo: s.titulo, subtitulo: s.seccion, tipo: s.tipo_grafico, datos, insight: s.insight };
}

function adaptarTabla(s) {
  // dos formas posibles en data: dict plano {label: valor} (ej. top10 días)
  // o dict anidado {fila: {col: valor}} (ej. fase por país) — se detecta y
  // arma columnas/filas para renderTablaGenerica en cualquiera de los casos.
  const entradas = Object.entries(s.data);
  const esAnidado = entradas.length > 0 && typeof entradas[0][1] === "object" && entradas[0][1] !== null;
  if (esAnidado) {
    const columnasDatos = [...new Set(entradas.flatMap(([, v]) => Object.keys(v)))];
    return {
      titulo: s.titulo, subtitulo: s.seccion,
      columnas: [s.seccion, ...columnasDatos],
      filas: entradas.map(([fila, vals]) => [fila, ...columnasDatos.map((c) => fmt(vals[c] ?? "-"))]),
      insight: s.insight,
    };
  }
  return {
    titulo: s.titulo, subtitulo: s.seccion,
    columnas: ["Item", "Valor"],
    filas: entradas.map(([k, v]) => [k, fmt(v)]),
    insight: s.insight,
  };
}

function main() {
  if (!fs.existsSync(IN_PATH)) {
    console.error(
      `\n❌ No encontré: ${IN_PATH}\n\n` +
      `Corré primero: python etl/05_indicadores.py\n`
    );
    process.exit(1);
  }
  const payload = JSON.parse(fs.readFileSync(IN_PATH, "utf8"));

  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333" x 7.5", mismo canvas que asume render_engine.js
  pres.author = "ETL Nissei SAC";
  pres.title = "Indicadores de Atención al Cliente — Nissei — Junio 2026";

  let ok = 0;
  for (const s of payload.slides) {
    try {
      if (s.tipo_slide === "portada") {
        renderPortada(pres, adaptarPortada(s));
      } else if (s.tipo_slide === "kpi_row") {
        renderKpiChart(pres, adaptarKpiRow(s));
      } else if (s.tipo_slide === "grafico") {
        renderGraficoSolo(pres, adaptarGraficoSolo(s));
      } else if (s.tipo_slide === "tabla") {
        renderTablaGenerica(pres, adaptarTabla(s));
      } else {
        console.warn(`  [omitida] slide ${s.id} "${s.titulo}": tipo_slide desconocido (${s.tipo_slide})`);
        continue;
      }
      ok += 1;
      console.log(`  slide ${s.id} OK — ${s.titulo}`);
    } catch (err) {
      console.error(`  [ERROR] slide ${s.id} "${s.titulo}": ${err.message}`);
    }
  }

  // hallazgos.json es OPCIONAL — lo escribe un agente LLM siguiendo
  // 06_insights_prompt.md, no un script determinístico. Si todavía no
  // corrió ese paso, el deck se genera igual sin estas slides.
  // Una slide POR hallazgo (no una grilla de tarjetas chicas): con letra
  // grande se lee de lejos, que es justo el caso de uso de una presentación.
  let hallazgosSlides = 0;
  if (fs.existsSync(HALLAZGOS_PATH)) {
    const { hallazgos } = JSON.parse(fs.readFileSync(HALLAZGOS_PATH, "utf8"));
    hallazgos.forEach((h) => {
      renderHallazgoUnico(pres, {
        titulo: h.titulo, subtitulo: "Hallazgo — Información para Insights",
        texto: h.texto, fuente: h.fuente, color: h.color,
      });
      hallazgosSlides += 1;
      console.log(`  slide hallazgo ${hallazgosSlides} OK — ${h.titulo}`);
    });
  } else {
    console.log(`  [sin hallazgos] ${HALLAZGOS_PATH} no existe todavía — ver 06_insights_prompt.md`);
  }

  pres.writeFile({ fileName: OUT_PATH }).then(() => {
    console.log(`\n${ok}/${payload.slides.length} slides de datos + ${hallazgosSlides} de hallazgos -> ${OUT_PATH}`);
    if (payload.omitidas?.length) {
      console.log(`(${payload.omitidas.length} indicadores de indicadores.md quedaron fuera por falta de dato real — ver out/presentacion/indicadores_slides.json.omitidas)`);
    }
  });
}

main();
