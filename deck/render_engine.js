// render_engine.js
// Motor de renderizado reutilizable. Se escribe UNA vez.
// Cada slide del deck final es un objeto chico (~10-20 líneas) que apunta
// a una de estas funciones — el LLM (o un script) solo genera esos objetos,
// nunca vuelve a escribir código de pptxgenjs desde cero.
//
// npm install pptxgenjs
//
// Canvas: LAYOUT_WIDE = 13.333" x 7.5" (16:9). Todas las coordenadas de este
// archivo asumen ese tamaño — si build_deck.js cambia el layout, hay que
// re-derivar MARGIN/CW/CH acá también.

const pptxgen = require("pptxgenjs");

// -------- paleta / tema (sección 4 del prompt reconstruido) --------
const TEMA = {
  bg: "0B1B2E",
  acento: "2DD9C4",
  alerta: "FF6B4A",
  texto: "FFFFFF",
  textoSec: "B8C4D0",
};

// -------- layout base (sección 4: 16:9, título arriba-izq, KPIs como fila) --------
const SLIDE_W = 13.333;
const SLIDE_H = 7.5;
const MARGIN = 0.5;
const CW = SLIDE_W - 2 * MARGIN; // 12.333 — ancho de contenido
const TITLE_Y = 0.45;
const SUBTITLE_Y = 1.05;
const CONTENT_Y = 1.7; // debajo de título+subtítulo
const INSIGHT_Y = 6.65; // el footer mide 0.3 de alto -> termina en 6.95, dentro del margen inferior de 0.5

// -------- tipografía (sección 4: título 36-44 / subtítulo 16-18 / KPI 36-44 / body 13-16) --------
const FS = {
  titulo: 32, // un poco por debajo del rango de portada para que quepa con contenido debajo
  tituloPortada: 44,
  subtitulo: 16,
  kpiValor: 36,
  kpiLabel: 12,
  kpiExtra: 10,
  body: 13,
  insight: 12,
};

function nuevaSlide(pres) {
  const s = pres.addSlide();
  s.background = { color: TEMA.bg };
  return s;
}

// tope de caracteres a partir del cual un título de 32pt arriesga pasar a 2
// líneas y pisar el subtítulo (la caja de título mide 0.55" de alto, para
// una sola línea) — bajar la fuente es más seguro que confiar en que todos
// los títulos futuros entren en una línea.
const TITULO_LARGO_UMBRAL = 55;

function tituloYSubtitulo(s, spec, tituloFS = FS.titulo) {
  const fs = spec.titulo.length > TITULO_LARGO_UMBRAL ? tituloFS - 6 : tituloFS;
  s.addText(spec.titulo, {
    x: MARGIN, y: TITLE_Y, w: CW, h: 0.55, fontSize: fs, bold: true, color: TEMA.texto,
  });
  if (spec.subtitulo) {
    s.addText(spec.subtitulo, {
      x: MARGIN, y: SUBTITLE_Y, w: CW, h: 0.4, fontSize: FS.subtitulo, color: TEMA.textoSec,
    });
  }
}

function insightFooter(s, spec, y = INSIGHT_Y) {
  if (spec.insight) {
    s.addText(spec.insight, {
      x: MARGIN, y, w: CW, h: 0.3, fontSize: FS.insight, italic: true, color: TEMA.textoSec,
    });
  }
}

// --------------------------------------------------------------------
// TIPO 1: portada
// spec = { titulo, subtitulo, metricas: ["179.340 conv.", "37 agentes", ...] }
// --------------------------------------------------------------------
function renderPortada(pres, spec) {
  const s = nuevaSlide(pres);
  s.addText(spec.titulo, {
    x: MARGIN, y: 2.6, w: CW, h: 1.3, fontSize: FS.tituloPortada, bold: true, color: TEMA.texto,
  });
  s.addText(spec.subtitulo, {
    x: MARGIN, y: 3.9, w: CW, h: 0.5, fontSize: FS.subtitulo + 2, color: TEMA.acento,
  });
  s.addText(spec.metricas.join("   ·   "), {
    x: MARGIN, y: 5.9, w: CW, h: 0.5, fontSize: FS.body, color: TEMA.textoSec,
  });
}

// --------------------------------------------------------------------
// TIPO 2: KPI row + chart + insight
// spec = { titulo, subtitulo, kpis: [{label, valor, extra}], chart: {tipo, tabla, titulo}, insight }
// --------------------------------------------------------------------
function renderKpiChart(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  const anchoKpi = CW / spec.kpis.length;
  spec.kpis.forEach((k, i) => {
    const x = MARGIN + i * anchoKpi;
    s.addText(k.valor, { x, y: CONTENT_Y, w: anchoKpi - 0.2, h: 0.7, fontSize: FS.kpiValor, bold: true, color: TEMA.acento });
    s.addText(k.label, { x, y: CONTENT_Y + 0.75, w: anchoKpi - 0.2, h: 0.35, fontSize: FS.kpiLabel, color: TEMA.textoSec });
    if (k.extra) s.addText(k.extra, { x, y: CONTENT_Y + 1.1, w: anchoKpi - 0.2, h: 0.3, fontSize: FS.kpiExtra, color: TEMA.textoSec });
  });

  if (spec.chart) {
    s.addChart(tipoChart(pres, spec.chart.tipo), spec.chart.tabla, {
      x: MARGIN, y: CONTENT_Y + 1.6, w: CW, h: 3.2,
      showTitle: !!spec.chart.titulo, title: spec.chart.titulo,
      titleColor: TEMA.texto, titleFontSize: 13,
      showValue: true, dataLabelColor: TEMA.texto, dataLabelFontSize: 11,
      dataLabelFormatCode: spec.chart.formatoValor || "#,##0",
      chartColors: [TEMA.acento, TEMA.alerta, "F4C542", "8C7AE6"],
      chartColorsOpacity: 90,
      showLegend: spec.chart.tabla.length > 1,
      catAxisLabelColor: TEMA.textoSec, valAxisLabelColor: TEMA.textoSec,
      valGridLine: { color: "1E3350", size: 0.5 },
      catGridLine: { style: "none" },
    });
  }
  insightFooter(s, spec);
}

// pres.charts NO existe en pptxgenjs (el namespace correcto es pres.ChartType,
// como en renderRanking) — este helper centraliza el mapeo "tipo" -> ChartType
// real para que ningún renderer vuelva a fallar en silencio contra el fallback.
function tipoChart(pres, tipo) {
  const MAPA = {
    barra: pres.ChartType.bar, barra_horizontal: pres.ChartType.bar,
    barra_vertical: pres.ChartType.bar, torta: pres.ChartType.pie,
    linea: pres.ChartType.line, bar: pres.ChartType.bar,
    pie: pres.ChartType.pie, line: pres.ChartType.line,
  };
  return MAPA[tipo] || pres.ChartType.bar;
}

// --------------------------------------------------------------------
// TIPO 3: hallazgos (tarjetas)
// spec = { titulo, subtitulo, tarjetas: [{titulo, texto, color}] }   -- 3 o 6 tarjetas
// --------------------------------------------------------------------
function renderHallazgos(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec, FS.titulo);

  const areaYTop = spec.subtitulo ? CONTENT_Y : CONTENT_Y - 0.5;
  const areaHMax = INSIGHT_Y - 0.2 - areaYTop;
  // grilla: 4 tarjetas se ven mejor en 2x2 que en 3+1 desbalanceado
  const cols = spec.tarjetas.length === 4 ? 2 : Math.min(3, spec.tarjetas.length);
  const rows = Math.ceil(spec.tarjetas.length / cols);
  const gap = 0.3;
  const w = (CW - gap * (cols - 1)) / cols;
  const hMax = 2.4; // tope: tarjetas cortas no deben estirarse a ocupar todo el alto disponible
  const h = Math.min(hMax, (areaHMax - gap * (rows - 1)) / rows);
  const bloqueH = h * rows + gap * (rows - 1);
  const areaY = areaYTop + Math.max(0, (areaHMax - bloqueH) / 2); // centrado vertical del bloque

  spec.tarjetas.forEach((t, i) => {
    const col = i % cols, row = Math.floor(i / cols);
    const x = MARGIN + col * (w + gap), y = areaY + row * (h + gap);
    // si la tarjeta tiene color de fondo brillante (acento/alerta), el texto
    // gris claro pensado para fondo oscuro pierde contraste — se invierte a
    // oscuro, mismo criterio que ya usa renderFunnel para texto sobre barras
    // de color. Sin color explícito, la tarjeta es oscura y sigue en blanco/gris.
    const sobreColor = !!t.color;
    const colorTitulo = sobreColor ? TEMA.bg : TEMA.texto;
    const colorTexto = sobreColor ? TEMA.bg : TEMA.textoSec;
    // texto largo (>200 caracteres) desborda la tarjeta a 12pt — se reduce la
    // fuente en vez de dejar que el texto se salga del recuadro.
    const fsTexto = t.texto.length > 260 ? 10 : t.texto.length > 200 ? 11 : 12;
    s.addShape("roundRect", { x, y, w, h, fill: { color: t.color || "16293F" }, line: { type: "none" }, rectRadius: 0.08 });
    s.addText(t.titulo, { x: x + 0.2, y: y + 0.15, w: w - 0.4, h: 0.5, fontSize: 15, bold: true, color: colorTitulo });
    s.addText(t.texto, { x: x + 0.2, y: y + 0.65, w: w - 0.4, h: h - 0.8, fontSize: fsTexto, color: colorTexto, valign: "top" });
  });
}

// --------------------------------------------------------------------
// TIPO 3b: hallazgo único, una tarjeta grande por slide — para cuando el
// texto necesita ser legible de lejos (proyección) y comprimir 6 tarjetas
// por slide deja la letra muy chica. Cada hallazgo (out/presentacion/
// hallazgos.json) se convierte en UNA slide con su propio título.
// spec = { titulo, subtitulo, texto, fuente, color }
// --------------------------------------------------------------------
function renderHallazgoUnico(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  const areaY = CONTENT_Y, areaH = INSIGHT_Y - 0.3 - areaY;
  const sobreColor = !!spec.color;
  const colorTexto = sobreColor ? TEMA.bg : TEMA.texto;
  const colorFuente = sobreColor ? TEMA.bg : TEMA.textoSec;
  // texto largo sigue necesitando bajar un poco la fuente, pero con una sola
  // tarjeta por slide el piso es mucho más alto que en la grilla (20pt vs 10-12pt).
  const fsTexto = spec.texto.length > 380 ? 18 : spec.texto.length > 260 ? 20 : 22;

  s.addShape("roundRect", {
    x: MARGIN, y: areaY, w: CW, h: areaH,
    fill: { color: spec.color || "16293F" }, line: { type: "none" }, rectRadius: 0.06,
  });
  s.addText(spec.texto, {
    x: MARGIN + 0.5, y: areaY + 0.35, w: CW - 1, h: areaH - (spec.fuente ? 0.9 : 0.6),
    fontSize: fsTexto, color: colorTexto, valign: "middle", lineSpacingMultiple: 1.3,
  });
  if (spec.fuente) {
    s.addText(`Fuente: ${spec.fuente}`, {
      x: MARGIN + 0.5, y: areaY + areaH - 0.5, w: CW - 1, h: 0.35,
      fontSize: 11, italic: true, color: colorFuente,
    });
  }
}

// --------------------------------------------------------------------
// TIPO 4: ranking con semáforo (agentes, etc.)
// spec = { titulo, subtitulo, items: [{nombre, valor}], umbral: [ {max, color}, ... ], serieName }
// --------------------------------------------------------------------
function renderRanking(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  const colorPara = (v) => {
    const regla = (spec.umbral || []).find((u) => v <= u.max);
    return regla ? regla.color : TEMA.acento;
  };

  const items = spec.items.length > MAX_BARRAS ? spec.items.slice(0, MAX_BARRAS) : spec.items;
  const tabla = [{ name: spec.serieName || "Valor", labels: items.map((i) => i.nombre), values: items.map((i) => i.valor) }];
  s.addChart(pres.ChartType.bar, tabla, {
    x: MARGIN, y: CONTENT_Y, w: CW, h: INSIGHT_Y - 0.2 - CONTENT_Y, barDir: "bar",
    chartColors: items.map((i) => colorPara(i.valor)),
    showValue: true, showLegend: false,
    catAxisLabelColor: TEMA.textoSec, valAxisLabelColor: TEMA.textoSec,
    dataLabelColor: TEMA.texto,
    valGridLine: { color: "1E3350", size: 0.5 },
    catGridLine: { style: "none" },
  });
  insightFooter(s, spec);
}

// --------------------------------------------------------------------
// TIPO 5: flujo tipo Sankey simplificado (columnas de nodos + conectores)
// pptxgenjs no tiene un chart Sankey nativo, así que esto es una aproximación:
// columnas de tarjetas por nivel, con líneas conectando el nivel anterior al
// siguiente y el número al lado de cada nodo.
// spec = { titulo, subtitulo, niveles: [ { nombre, items: [{label, valor}] }, ... ], insight }
// --------------------------------------------------------------------
function renderSankey(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  const nCols = spec.niveles.length;
  const areaX = MARGIN, areaY = CONTENT_Y + 0.35, areaW = CW, areaH = INSIGHT_Y - 0.3 - areaY;
  const gapCols = 0.6;
  const colW = (areaW - gapCols * (nCols - 1)) / nCols;

  const MIN_H = 0.45;
  const centros = spec.niveles.map((nivel, col) => {
    const items = nivel.items;
    const total = items.reduce((a, it) => a + it.valor, 0) || 1;
    const x = areaX + col * (colW + gapCols);
    const gapItems = 0.15;
    const alturaDisponible = areaH - gapItems * (items.length - 1);
    // reservar el piso mínimo para cada ítem y repartir el resto proporcional al valor,
    // así la suma de alturas NUNCA excede areaH sin importar cuántos ítems chicos haya
    const pisoTotal = MIN_H * items.length;
    const extra = Math.max(0, alturaDisponible - pisoTotal);
    const alturas = items.map((it) => MIN_H + extra * (it.valor / total));
    let cursorY = areaY;
    const itemCentros = items.map((it, i) => {
      const h = alturas[i];
      const cy = cursorY + h / 2;
      s.addShape("roundRect", {
        x, y: cursorY, w: colW, h,
        fill: { color: "16293F" }, line: { type: "none" }, rectRadius: 0.06,
      });
      s.addText(`${it.label}\n${it.valor.toLocaleString("es-PY")}`, {
        x, y: cursorY, w: colW, h, fontSize: 12, color: TEMA.texto,
        align: "center", valign: "middle", bold: true,
      });
      cursorY += h + gapItems;
      return { y: cy, h };
    });
    s.addText(nivel.nombre, {
      x, y: areaY - 0.4, w: colW, h: 0.3, fontSize: 12, color: TEMA.acento, bold: true,
    });
    return itemCentros;
  });

  for (let col = 0; col < nCols - 1; col++) {
    const x1 = areaX + col * (colW + gapCols) + colW;
    const x2 = areaX + (col + 1) * (colW + gapCols);
    centros[col].forEach((from, i) => {
      const to = centros[col + 1][Math.min(i, centros[col + 1].length - 1)];
      s.addShape("line", {
        x: x1, y: from.y, w: x2 - x1, h: to.y - from.y,
        line: { color: TEMA.textoSec, width: 1.25 },
      });
    });
  }

  insightFooter(s, spec);
}

// --------------------------------------------------------------------
// TIPO 6: matriz de priorización 2x2 (impacto vs esfuerzo, u otros ejes)
// spec = { titulo, subtitulo, ejeX, ejeY, cuadrantes: { q1_nombre: [items], ... }, insight }
// cuadrantes va en orden: superior-izq, superior-der, inferior-izq, inferior-der
// --------------------------------------------------------------------
function renderMatrizPriorizacion(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  const areaX = MARGIN + 0.7, areaY = CONTENT_Y + 0.3;
  const areaW = CW - 0.7, areaH = INSIGHT_Y - 0.55 - areaY;
  const halfW = areaW / 2, halfH = areaH / 2;
  const nombres = Object.keys(spec.cuadrantes);
  const colores = ["2DD9C4", "22C3A6", "F4C542", "FF6B4A"];
  const posiciones = [
    { x: areaX, y: areaY },
    { x: areaX + halfW, y: areaY },
    { x: areaX, y: areaY + halfH },
    { x: areaX + halfW, y: areaY + halfH },
  ];

  nombres.forEach((nombre, i) => {
    const pos = posiciones[i];
    s.addShape("rect", {
      x: pos.x, y: pos.y, w: halfW - 0.06, h: halfH - 0.06,
      fill: { color: "16293F" }, line: { color: TEMA.bg, width: 1.5 },
    });
    s.addText(nombre, {
      x: pos.x + 0.18, y: pos.y + 0.12, w: halfW - 0.4, h: 0.35,
      fontSize: 14, bold: true, color: colores[i % colores.length],
    });
    const items = spec.cuadrantes[nombre] || [];
    s.addText(
      items.map((it, idx) => ({
        text: it,
        options: { bullet: true, breakLine: idx < items.length - 1, color: TEMA.textoSec, fontSize: 11 },
      })),
      { x: pos.x + 0.2, y: pos.y + 0.55, w: halfW - 0.5, h: halfH - 0.7, valign: "top", margin: 0 }
    );
  });

  s.addText(`→ ${spec.ejeX || ""}`, { x: areaX, y: areaY + areaH + 0.08, w: areaW, h: 0.3, fontSize: 12, color: TEMA.textoSec, align: "center" });
  s.addText(`↑ ${spec.ejeY || ""}`, {
    x: MARGIN - 0.1, y: areaY - 0.05, w: 0.9, h: 0.3, fontSize: 11, color: TEMA.textoSec,
    align: "left", valign: "top", wrap: false,
  });

  insightFooter(s, spec, INSIGHT_Y);
}

// --------------------------------------------------------------------
// TIPO 7: funnel (embudo de etapas descendentes)
// spec = { titulo, subtitulo, etapas: [{label, valor}], insight }
// --------------------------------------------------------------------
function renderFunnel(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  const max = Math.max(...spec.etapas.map((e) => e.valor)) || 1;
  const areaX = MARGIN, areaY = CONTENT_Y + 0.2, areaW = CW;
  const gap = 0.2;
  const areaH = INSIGHT_Y - 0.3 - areaY;
  const rowH = (areaH - gap * (spec.etapas.length - 1)) / spec.etapas.length;
  const colores = [TEMA.acento, "22C3A6", "F4C542", TEMA.alerta];

  spec.etapas.forEach((etapa, i) => {
    const w = Math.max(2.2, (etapa.valor / max) * areaW);
    const x = areaX + (areaW - w) / 2;
    const y = areaY + i * (rowH + gap);
    s.addShape("roundRect", {
      x, y, w, h: rowH, fill: { color: colores[i % colores.length] }, line: { type: "none" }, rectRadius: 0.06,
    });
    s.addText(`${etapa.label}   ${etapa.valor.toLocaleString("es-PY")}`, {
      x, y, w, h: rowH, fontSize: 14, bold: true, color: TEMA.bg, align: "center", valign: "middle",
    });
  });

  insightFooter(s, spec);
}

// --------------------------------------------------------------------
// TIPO 8: tabla comparativa por país (mismas columnas en cada instancia)
// spec = { titulo, subtitulo, columnas: ["País", "col1", "col2", ...],
//          filas: [ { pais, valores: [v1, v2, ...] }, ... ]  -- ya en orden fijo, insight }
// --------------------------------------------------------------------
function renderTablaComparativa(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  const header = spec.columnas.map((c) => ({
    text: c, options: { bold: true, color: TEMA.bg, fill: { color: TEMA.acento }, fontSize: 13 },
  }));
  const filas = spec.filas.map((f) => [
    { text: f.pais, options: { bold: true, color: TEMA.texto, fill: { color: "16293F" }, fontSize: 12 } },
    ...f.valores.map((v) => ({
      text: String(v), options: { color: TEMA.textoSec, fill: { color: "16293F" }, fontSize: 12 },
    })),
  ]);

  s.addTable([header, ...filas], {
    x: MARGIN, y: CONTENT_Y, w: CW, h: Math.min(4.5, 0.6 * (spec.filas.length + 1)),
    border: { pt: 1, color: TEMA.bg },
    autoPage: false,
  });

  insightFooter(s, spec);
}

// -------- topes defensivos --------
// aunque 05_indicadores.py ya recorta a top-15 en los rankings largos, estos
// límites viven acá también: si mañana cambia el script de origen y manda una
// lista sin recortar, la slide no debe romperse por overflow — se trunca y se
// suma el resto en "Otros" en vez de desbordar el layout.
const MAX_BARRAS = 15;
const MAX_FILAS_TABLA = 20;

function truncarConOtros(entradas, max) {
  // entradas: [ [label, valor], ... ] ya ordenadas de mayor a menor
  if (entradas.length <= max) return entradas;
  const top = entradas.slice(0, max - 1);
  const resto = entradas.slice(max - 1).reduce((a, [, v]) => a + (Number(v) || 0), 0);
  return [...top, ["Otros", resto]];
}

// --------------------------------------------------------------------
// TIPO 9: gráfico standalone (barra/torta/línea), sin fila de KPIs — para
// distribuciones que no tienen un "número resumen" natural al lado.
// spec = { titulo, subtitulo, tipo: "barra_horizontal"|"barra_vertical"|"torta"|"linea",
//          datos: { label: valor, ... }, serieName, insight }
// --------------------------------------------------------------------
function renderGraficoSolo(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  // línea y barra_vertical representan categorías ORDENADAS (hora del día,
  // día de semana) — tienen que mantener el orden tal cual llega en "datos",
  // no reordenar por magnitud (si no, un pico un miércoles cualquiera
  // desordenaría la semana y el eje dejaría de leerse como calendario).
  // barra_horizontal y torta sí son rankings: ahí ordenar de mayor a menor
  // es lo esperado, y con muchas categorías se trunca a top-N + "Otros".
  const esOrdenTemporal = spec.tipo === "linea" || spec.tipo === "barra_vertical";
  const entradas = esOrdenTemporal
    ? Object.entries(spec.datos)
    : truncarConOtros(Object.entries(spec.datos).sort((a, b) => b[1] - a[1]), MAX_BARRAS);
  const tabla = [{ name: spec.serieName || spec.titulo, labels: entradas.map(([l]) => String(l)), values: entradas.map(([, v]) => Number(v) || 0) }];
  const esTorta = spec.tipo === "torta";

  s.addChart(tipoChart(pres, spec.tipo), tabla, {
    x: MARGIN, y: CONTENT_Y, w: CW, h: INSIGHT_Y - 0.2 - CONTENT_Y,
    barDir: spec.tipo === "barra_vertical" ? "col" : "bar",
    showValue: !esTorta,
    showPercent: esTorta,
    dataLabelPosition: esTorta ? "outEnd" : undefined,
    showLegend: esTorta,
    // en torta la etiqueta queda AFUERA de la porción (dataLabelPosition
    // "outEnd"), sobre el fondo oscuro de la slide, no sobre el color de la
    // porción — por eso blanco funciona ahí igual que en el resto del deck.
    // En barra/línea la etiqueta va sobre la grilla oscura, también blanco.
    dataLabelColor: TEMA.texto,
    dataLabelFormatCode: esTorta ? "0%" : "#,##0",
    chartColors: [TEMA.acento, TEMA.alerta, "F4C542", "8C7AE6", "22C3A6", "6C8EBF"],
    chartColorsOpacity: 90,
    catAxisLabelColor: TEMA.textoSec, valAxisLabelColor: TEMA.textoSec,
    legendColor: TEMA.textoSec,
    valGridLine: { color: "1E3350", size: 0.5 },
    catGridLine: { style: "none" },
  });
  insightFooter(s, spec);
}

// --------------------------------------------------------------------
// TIPO 10: tabla genérica de 2 columnas (label/valor) — para distribuciones
// que se leen mejor como tabla que como gráfico (ej. top-N días, fase por país).
// spec = { titulo, subtitulo, columnas: ["Label","Valor"], filas: [[label,valor],...], insight }
// --------------------------------------------------------------------
function renderTablaGenerica(pres, spec) {
  const s = nuevaSlide(pres);
  tituloYSubtitulo(s, spec);

  const filas = spec.filas.slice(0, MAX_FILAS_TABLA);
  const header = spec.columnas.map((c) => ({
    text: c, options: { bold: true, color: TEMA.bg, fill: { color: TEMA.acento }, fontSize: 13 },
  }));
  const cuerpo = filas.map((fila) => fila.map((valor, i) => ({
    text: String(valor),
    options: {
      color: i === 0 ? TEMA.texto : TEMA.textoSec,
      bold: i === 0,
      fill: { color: "16293F" },
      fontSize: 12,
    },
  })));

  s.addTable([header, ...cuerpo], {
    x: MARGIN, y: CONTENT_Y, w: CW, h: Math.min(4.8, 0.5 * (cuerpo.length + 1)),
    border: { pt: 1, color: TEMA.bg },
    autoPage: false,
  });
  insightFooter(s, spec);
}

module.exports = {
  renderPortada, renderKpiChart, renderHallazgos, renderHallazgoUnico, renderRanking,
  renderSankey, renderMatrizPriorizacion, renderFunnel, renderTablaComparativa,
  renderGraficoSolo, renderTablaGenerica,
  TEMA,
};
