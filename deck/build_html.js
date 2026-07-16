// build_html.js — genera un reporte .html de una sola página scrolleable,
// a partir del MISMO out/presentacion/indicadores_slides.json que usa
// build_deck.js para el .pptx. Mismo tema oscuro, mismas reglas de layout
// (orden cronológico en series de tiempo, tope de categorías en barras,
// contraste de texto) — pero sin ninguna librería externa: todo es CSS/SVG
// inline, así el .html final es un solo archivo autocontenido, se abre con
// doble clic y funciona sin conexión a internet.
//
// Uso: node build_html.js
// Salida: out/presentacion/reporte.html

const fs = require("fs");
const path = require("path");

const ROOT = path.join(__dirname, "..");
const IN_PATH = path.join(ROOT, "out/presentacion/indicadores_slides.json");
const HALLAZGOS_PATH = path.join(ROOT, "out/presentacion/hallazgos.json");
const OUT_PATH = path.join(ROOT, "out/presentacion/reporte.html");

const TEMA = {
  bg: "#0B1B2E", card: "#16293F", acento: "#2DD9C4",
  alerta: "#FF6B4A", texto: "#FFFFFF", textoSec: "#B8C4D0",
};
const PALETA = ["#2DD9C4", "#FF6B4A", "#F4C542", "#8C7AE6", "#22C3A6", "#6C8EBF"];
const MAX_BARRAS = 15; // mismo tope que render_engine.js (pptx), por consistencia

function esc(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
function fmt(n) {
  return typeof n === "number" ? n.toLocaleString("es-PY") : esc(n);
}
function truncarConOtros(entradas, max) {
  if (entradas.length <= max) return entradas;
  const top = entradas.slice(0, max - 1);
  const resto = entradas.slice(max - 1).reduce((a, [, v]) => a + (Number(v) || 0), 0);
  return [...top, ["Otros", resto]];
}
function soloNumericas(data) {
  return Object.entries(data || {}).filter(([, v]) => typeof v === "number");
}

function renderKpiRow(data) {
  const items = Object.entries(data).filter(([, v]) => v !== null && v !== undefined);
  return `<div class="kpi-row">${items.map(([k, v]) => `
    <div class="kpi"><div class="kpi-valor">${fmt(v)}</div><div class="kpi-label">${esc(k)}</div></div>
  `).join("")}</div>`;
}

function renderBarraHorizontal(data) {
  const entradas = truncarConOtros(soloNumericas(data).sort((a, b) => b[1] - a[1]), MAX_BARRAS);
  const max = Math.max(...entradas.map(([, v]) => v), 1);
  return `<div class="barras-h">${entradas.map(([k, v], i) => `
    <div class="barra-h-fila">
      <div class="barra-h-label" title="${esc(k)}">${esc(k)}</div>
      <div class="barra-h-track"><div class="barra-h-fill" style="width:${(v / max * 100).toFixed(1)}%;background:${PALETA[i % PALETA.length]}"></div></div>
      <div class="barra-h-valor">${fmt(v)}</div>
    </div>
  `).join("")}</div>`;
}

// barra_vertical: NO reordena por magnitud — preserva el orden que ya trae
// el dato (día de semana, hora del día), igual que render_engine.js.
function renderBarraVertical(data) {
  const entradas = soloNumericas(data);
  const max = Math.max(...entradas.map(([, v]) => v), 1);
  return `<div class="barras-v">${entradas.map(([k, v], i) => `
    <div class="barra-v-col">
      <div class="barra-v-valor">${fmt(v)}</div>
      <div class="barra-v-track"><div class="barra-v-fill" style="height:${(v / max * 100).toFixed(1)}%;background:${PALETA[i % PALETA.length]}"></div></div>
      <div class="barra-v-label">${esc(k)}</div>
    </div>
  `).join("")}</div>`;
}

// linea: mismo criterio, orden original (ej. hora 0-23), nunca por magnitud.
function renderLinea(data) {
  const entradas = soloNumericas(data);
  const max = Math.max(...entradas.map(([, v]) => v), 1);
  const W = 900, H = 260, PAD = 34;
  const stepX = (W - PAD * 2) / Math.max(entradas.length - 1, 1);
  const xy = entradas.map(([k, v], i) => ({
    x: PAD + i * stepX, y: H - PAD - (v / max) * (H - PAD * 2), k, v,
  }));
  const puntos = xy.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const circles = xy.map((p) => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="3" fill="${TEMA.acento}"><title>${esc(p.k)}: ${fmt(p.v)}</title></circle>`).join("");
  const cadaCuanto = Math.max(1, Math.ceil(xy.length / 12));
  const labels = xy.filter((_, i) => i % cadaCuanto === 0)
    .map((p) => `<text x="${p.x.toFixed(1)}" y="${H - 8}" fill="${TEMA.textoSec}" font-size="10" text-anchor="middle">${esc(p.k)}</text>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" class="linea-svg" role="img">
    <polyline points="${puntos}" fill="none" stroke="${TEMA.acento}" stroke-width="2"/>
    ${circles}${labels}
  </svg>`;
}

function renderTorta(data) {
  const entradas = truncarConOtros(soloNumericas(data).sort((a, b) => b[1] - a[1]), MAX_BARRAS);
  const total = entradas.reduce((a, [, v]) => a + v, 0) || 1;
  let acc = 0;
  const stops = entradas.map(([, v], i) => {
    const start = (acc / total) * 100;
    acc += v;
    const end = (acc / total) * 100;
    return `${PALETA[i % PALETA.length]} ${start.toFixed(2)}% ${end.toFixed(2)}%`;
  }).join(", ");
  const legend = entradas.map(([k, v], i) => `
    <div class="legend-item"><span class="legend-dot" style="background:${PALETA[i % PALETA.length]}"></span>${esc(k)} — ${(v / total * 100).toFixed(0)}%</div>
  `).join("");
  return `<div class="torta-wrap"><div class="torta" style="background:conic-gradient(${stops})"></div><div class="legend">${legend}</div></div>`;
}

function renderTabla(data) {
  const entradas = Object.entries(data);
  const esAnidado = entradas.length > 0 && typeof entradas[0][1] === "object" && entradas[0][1] !== null;
  if (esAnidado) {
    const cols = [...new Set(entradas.flatMap(([, v]) => Object.keys(v)))];
    return `<table class="tabla"><thead><tr><th></th>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
      <tbody>${entradas.map(([fila, vals]) => `<tr><td class="tabla-rowhead">${esc(fila)}</td>${cols.map((c) => `<td>${fmt(vals[c] ?? "-")}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }
  return `<table class="tabla"><thead><tr><th>Item</th><th>Valor</th></tr></thead>
    <tbody>${entradas.map(([k, v]) => `<tr><td class="tabla-rowhead">${esc(k)}</td><td>${fmt(v)}</td></tr>`).join("")}</tbody></table>`;
}

function renderGrafico(tipo, data) {
  if (tipo === "torta") return renderTorta(data);
  if (tipo === "linea") return renderLinea(data);
  if (tipo === "barra_vertical") return renderBarraVertical(data);
  return renderBarraHorizontal(data);
}

function renderSlide(s) {
  let cuerpo = "";
  if (s.tipo_slide === "portada") {
    cuerpo = `<div class="portada">${Object.entries(s.data).map(([k, v]) => `<span class="portada-metrica">${fmt(v)} <small>${esc(k.replace(/_/g, " "))}</small></span>`).join(" · ")}</div>`;
  } else if (s.tipo_slide === "kpi_row") {
    cuerpo = renderKpiRow(s.data);
  } else if (s.tipo_slide === "grafico") {
    cuerpo = renderGrafico(s.tipo_grafico, s.data);
  } else if (s.tipo_slide === "tabla") {
    cuerpo = renderTabla(s.data);
  } else {
    return "";
  }
  return `
  <section class="card" id="slide-${s.id}">
    <h3>${esc(s.titulo)}</h3>
    <div class="card-seccion">${esc(s.seccion)}</div>
    ${cuerpo}
    ${s.insight ? `<div class="nota">${esc(s.insight)}</div>` : ""}
    ${s.fuente ? `<div class="fuente">Fuente: ${esc(s.fuente)}</div>` : ""}
  </section>`;
}

function renderHallazgo(h) {
  const sobreColor = !!h.color;
  const bg = h.color ? `#${h.color}` : TEMA.card;
  const colorTexto = sobreColor ? "#0B1B2E" : TEMA.texto;
  const colorFuente = sobreColor ? "#0B1B2E" : TEMA.textoSec;
  return `
  <section class="card hallazgo" style="background:${bg}">
    <h3 style="color:${colorTexto}">${esc(h.titulo)}</h3>
    <p style="color:${colorTexto}">${esc(h.texto)}</p>
    ${h.fuente ? `<div class="fuente" style="color:${colorFuente}">Fuente: ${esc(h.fuente)}</div>` : ""}
  </section>`;
}

function main() {
  if (!fs.existsSync(IN_PATH)) {
    console.error(`\n❌ No encontré: ${IN_PATH}\n\nCorré primero: python etl/05_indicadores.py\n`);
    process.exit(1);
  }
  const payload = JSON.parse(fs.readFileSync(IN_PATH, "utf8"));
  const slides = payload.slides.filter((s) => ["portada", "kpi_row", "grafico", "tabla"].includes(s.tipo_slide));

  // agrupar por sección, en orden de primera aparición
  const secciones = [];
  const porSeccion = {};
  for (const s of slides) {
    if (!porSeccion[s.seccion]) { porSeccion[s.seccion] = []; secciones.push(s.seccion); }
    porSeccion[s.seccion].push(s);
  }

  let hallazgosHtml = "";
  if (fs.existsSync(HALLAZGOS_PATH)) {
    const { hallazgos } = JSON.parse(fs.readFileSync(HALLAZGOS_PATH, "utf8"));
    hallazgosHtml = `<h2 class="seccion-titulo">Hallazgos e Insights</h2>${hallazgos.map(renderHallazgo).join("")}`;
  }

  const cuerpoHtml = secciones.map((sec) => `
    <h2 class="seccion-titulo">${esc(sec)}</h2>
    ${porSeccion[sec].map(renderSlide).join("")}
  `).join("") + hallazgosHtml;

  const html = `<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Indicadores de Atención al Cliente</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  * { box-sizing: border-box; }
  body { margin: 0; background: ${TEMA.bg}; color: ${TEMA.texto}; font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }
  .contenedor { max-width: 980px; margin: 0 auto; padding: 40px 24px 80px; }
  h1 { font-size: 2.2rem; margin-bottom: 4px; }
  .subtitulo { color: ${TEMA.textoSec}; margin-top: 0; margin-bottom: 40px; }
  .seccion-titulo { font-size: 1.3rem; color: ${TEMA.acento}; border-bottom: 1px solid #1E3350; padding-bottom: 8px; margin-top: 48px; }
  .card { background: ${TEMA.card}; border-radius: 12px; padding: 24px 28px; margin: 20px 0; }
  .card h3 { margin: 0 0 4px; font-size: 1.15rem; }
  .card-seccion { color: ${TEMA.textoSec}; font-size: 0.85rem; margin-bottom: 16px; }
  .nota { color: ${TEMA.textoSec}; font-size: 0.85rem; font-style: italic; margin-top: 16px; }
  .fuente { color: #6C8EBF; font-size: 0.75rem; margin-top: 8px; }
  .portada { font-size: 1rem; color: ${TEMA.textoSec}; }
  .portada-metrica { color: ${TEMA.acento}; font-weight: 600; }
  .portada-metrica small { color: ${TEMA.textoSec}; font-weight: 400; }

  .kpi-row { display: flex; flex-wrap: wrap; gap: 28px; }
  .kpi-valor { font-size: 1.8rem; font-weight: 700; color: ${TEMA.acento}; }
  .kpi-label { color: ${TEMA.textoSec}; font-size: 0.8rem; }

  .barras-h { display: flex; flex-direction: column; gap: 8px; }
  .barra-h-fila { display: grid; grid-template-columns: minmax(120px,220px) 1fr 70px; align-items: center; gap: 10px; }
  .barra-h-label { font-size: 0.8rem; color: ${TEMA.textoSec}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .barra-h-track { background: #0F2138; border-radius: 4px; height: 16px; overflow: hidden; }
  .barra-h-fill { height: 100%; border-radius: 4px; }
  .barra-h-valor { font-size: 0.8rem; text-align: right; }

  .barras-v { display: flex; align-items: flex-end; gap: 6px; height: 220px; overflow-x: auto; padding-top: 20px; }
  .barra-v-col { display: flex; flex-direction: column; align-items: center; min-width: 34px; height: 100%; }
  .barra-v-track { flex: 1; width: 18px; background: #0F2138; border-radius: 3px; display: flex; align-items: flex-end; overflow: hidden; }
  .barra-v-fill { width: 100%; border-radius: 3px 3px 0 0; }
  .barra-v-valor { font-size: 0.65rem; color: ${TEMA.textoSec}; margin-bottom: 4px; }
  .barra-v-label { font-size: 0.65rem; color: ${TEMA.textoSec}; margin-top: 4px; }

  .torta-wrap { display: flex; align-items: center; gap: 32px; flex-wrap: wrap; }
  .torta { width: 180px; height: 180px; border-radius: 50%; flex-shrink: 0; }
  .legend { display: flex; flex-direction: column; gap: 6px; font-size: 0.85rem; }
  .legend-dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; }

  .linea-svg { width: 100%; height: auto; }

  table.tabla { border-collapse: collapse; width: 100%; font-size: 0.8rem; }
  table.tabla th { background: ${TEMA.acento}; color: #0B1B2E; text-align: left; padding: 8px 10px; }
  table.tabla td { padding: 8px 10px; border-bottom: 1px solid #0F2138; color: ${TEMA.textoSec}; }
  table.tabla td.tabla-rowhead { color: ${TEMA.texto}; font-weight: 600; }

  .hallazgo p { line-height: 1.5; }
  @media (max-width: 600px) {
    .barra-h-fila { grid-template-columns: 90px 1fr 55px; }
  }
</style>
</head>
<body>
  <div class="contenedor">
    <h1>Indicadores de Atención al Cliente</h1>
    <p class="subtitulo">Generado de ${esc(payload.generado_de || "out/agregados/*.json")}</p>
    ${cuerpoHtml}
  </div>
</body>
</html>`;

  fs.writeFileSync(OUT_PATH, html, "utf8");
  console.log(`${slides.length} slides + ${fs.existsSync(HALLAZGOS_PATH) ? "hallazgos" : "sin hallazgos"} -> ${OUT_PATH}`);
}

main();
