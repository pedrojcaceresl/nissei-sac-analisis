---
name: generar-presentacion-pptx
description: Cómo armar una presentación .pptx a partir de datos (JSON/CSV) sin que el texto o los gráficos queden superpuestos, ilegibles o con mal contraste. Usar cada vez que se genere o modifique un deck de slides con datos reales — antes de escribir código de layout desde cero.
---

# Armar una presentación de datos sin que quede rota

Esto **no es específico de este repo** — son las reglas que evitan los bugs
más comunes al generar un `.pptx` con datos reales (sea con `pptxgenjs`,
`python-pptx`, Google Slides API, o cualquier otra librería). Se escribió
después de encontrar estos bugs en la práctica, uno por uno, en decks
generados por agentes de IA: texto que se corta, texto negro sobre fondo
oscuro, gráficos de torta ilegibles, listas de 40 barras amontonadas,
series de tiempo ordenadas mal.

**Regla general: "no tiró error" no significa "se ve bien".** Un script
puede correr perfecto y generar una slide horrible. La única forma de
confiar en el resultado es renderizarlo a imagen y mirarlo (sección 7).

Si este repo ya tiene un motor de render (`deck/render_engine.js`), **reusá
esas funciones en vez de escribir posicionamiento a mano de nuevo** — ya
tienen estas reglas aplicadas. Esta guía es para cuando arrancás de cero o
armás un motor nuevo.

---

## 1. Canvas y zonas fijas (definilas UNA vez, no por slide)

Para 16:9 (el estándar de cualquier presentación moderna):

```
ancho total:  13.333"   alto total: 7.5"
margen:        0.5"     (los cuatro lados)
zona de título:      y = 0.45"  a  1.0"   (una sola línea, ~32pt)
zona de subtítulo:   y = 1.05"  a  1.45"
zona de contenido:   y = 1.7"   hasta y = 6.65"   (gráficos, KPIs, tablas)
zona de nota/fuente: y = 6.65"  a  6.95"   (texto chico, itálica)
```

Definilas como constantes una sola vez y todas las funciones de slide las
usan — nunca hardcodees coordenadas dentro de la lógica de una slide
puntual.

## 2. Contraste de texto: regla obligatoria, sin excepciones

- **Fondo oscuro → texto blanco o gris claro.** Nunca texto oscuro sobre
  fondo oscuro.
- **Fondo claro/brillante (una tarjeta de acento, una porción de torta
  saturada) → texto oscuro.** Nunca texto claro sobre fondo claro.
- Esto se decide **por el color del fondo del elemento específico**, no por
  el tema general de la slide. Una slide de fondo oscuro puede tener una
  tarjeta de acento brillante adentro — el texto DE ESA TARJETA tiene que
  invertirse a oscuro, aunque el resto de la slide sea claro sobre oscuro.
- En un gráfico de torta: **la etiqueta de valor NO debería ir pintada
  encima de la porción** (ese fondo cambia de color por categoría y es
  imposible elegir un color de texto que funcione para todas a la vez).
  Ponela afuera de la porción (`dataLabelPosition: "outEnd"` en pptxgenjs, o
  el equivalente), sobre el fondo general de la slide, y usá porcentaje en
  vez del número crudo.

## 3. Texto: nunca asumas que entra

- Contá el largo del string ANTES de decidir el tamaño de fuente. Si un
  título supera ~55 caracteres a 32pt, probablemente pase a 2 líneas y
  choque con lo que esté debajo — bajá la fuente unos puntos o reservá más
  alto para el título.
- Mismo criterio para texto de cuerpo largo (una tarjeta de hallazgo, una
  celda de tabla): definí 2-3 escalones de tamaño de fuente según la
  cantidad de caracteres, no un tamaño fijo para cualquier largo.
- Los números **siempre** con separador de miles (`#,##0` o el formato
  local que corresponda) — nunca un número crudo de 6+ dígitos pegado.

## 4. Gráficos de barra: orden y límite de categorías

- **Si el eje representa algo con orden natural** (hora del día, día de la
  semana, mes) → **mantené ese orden tal cual viene el dato.** NUNCA lo
  reordenes por magnitud — un gráfico de "conversaciones por hora" ordenado
  de mayor a menor deja de leerse como una curva de demanda y se vuelve un
  ranking sin sentido.
- **Si el eje es un ranking** (productos, agentes, países por volumen) →
  ahí sí, ordená de mayor a menor.
- **Tope de categorías**: no metas 30-40 barras en una slide. Cortá a las
  ~14-15 más grandes y agrupá el resto en una categoría "Otros" con la suma
  del resto — nunca las descartes en silencio, sumalas visiblemente.
- Barras horizontales para categorías con nombres largos (evita que las
  etiquetas se corten o se roten ilegibles); barras verticales solo para
  pocas categorías con nombres cortos (ej. días de la semana).

## 5. No inventes nombres de API — verificalos

Un bug real que pasó en este proyecto: se escribió `pres.charts.pie` cuando
la API real de la librería era `pres.ChartType.pie`. El código no tiraba
error (el `||` de fallback lo tapaba), pero la torta nunca se dibujaba bien.
**Antes de usar un método/propiedad de una librería de gráficos, confirmá
en su documentación real que existe con ese nombre exacto** — no lo
adivines por analogía con otra librería.

## 6. Reusar componentes, no escribir cada slide a mano

Armá una función por **tipo** de slide (portada, fila de KPIs, gráfico
solo, tabla, tarjeta de hallazgo/insight) que reciba datos como parámetro y
devuelva la slide ya armada, usando las zonas fijas de la sección 1. Cuando
necesites una slide nueva, llamás a la función con datos distintos — nunca
copiás/pegás código de posicionamiento y lo ajustás a mano por slide. Así,
si encontrás un bug de layout, lo arreglás una vez y se corrige en todas las
slides de ese tipo a la vez.

## 7. Verificación visual — el paso que nadie se puede saltear

Generar el `.pptx` y no mirarlo es la causa #1 de decks rotos. Convertilo a
imágenes y revisá cada una:

**macOS / Linux:**
```bash
soffice --headless --convert-to pdf --outdir out presentacion.pptx
pdftoppm -png -r 100 out/presentacion.pdf out/preview/slide
```

**Windows (PowerShell):**
```powershell
# LibreOffice suele estar en Program Files; ajustá la ruta si tu instalación es distinta
& "C:\Program Files\LibreOffice\program\soffice.exe" --headless --convert-to pdf --outdir out presentacion.pptx

# Para pasar el PDF a imágenes por slide, instalá poppler para Windows
# (choco install poppler, o descargalo de github.com/oschwartz10612/poppler-windows)
& "C:\poppler\Library\bin\pdftoppm.exe" -png -r 100 out\presentacion.pdf out\preview\slide
```

Si no tenés LibreOffice/poppler instalados en ningún SO, una alternativa es
pedirle al agente que abra el `.pptx` con PowerPoint/Keynote/Google Slides y
exporte cada slide como imagen manualmente, o usar un servicio online de
conversión pptx→imagen (evitá esto último si el contenido es sensible).

Después de generar las imágenes, **abrilas y mirá cada una** buscando:
- [ ] Texto cortado o que se sale del recuadro.
- [ ] Texto con poco contraste (oscuro sobre oscuro, claro sobre claro).
- [ ] Categorías de un eje en el orden equivocado.
- [ ] Números sin separador de miles.
- [ ] Un valor que domina el gráfico de forma sospechosa (puede ser un bug
      de datos, no del gráfico — revisá el dato de origen).
- [ ] Tarjetas o gráficos que se superponen entre sí.

Si encontrás algo, arreglalo en el código del motor de render (no
parcheando una slide puntual) y volvé a generar TODO el deck de nuevo antes
de dar por terminado.
