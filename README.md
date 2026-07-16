# Análisis SAC Nissei — Chat → Indicadores → Deck

Pipeline que convierte un export crudo de conversaciones de atención al
cliente (WhatsApp/Instagram/Facebook) en una presentación de indicadores
(`.pptx`) con datos reales, sin mandar el archivo crudo a ningún LLM y sin
inventar ningún número que no se pueda calcular del dato disponible.

Si estás abriendo este repo por primera vez (persona o agente), este archivo
te da todo lo necesario para entender qué hace cada cosa y cómo correrlo.

> ¿Querés replicar este proyecto desde cero, con otro dataset o en otro
> repo, usando un agente de IA para programarlo? Ese es un documento
> aparte: **[`DESDE_CERO.md`](DESDE_CERO.md)** — el paso a paso con el
> prompt exacto para cada fase.

---

## 0. Guía para quien nunca tocó este repo (y no quiere entenderlo, solo usarlo)

Si lo único que querés es **generar la presentación final con los
indicadores y los hallazgos**, no hace falta que leas nada más de este
archivo.

**La primera vez** (crear el entorno e instalar dependencias — un comando
distinto según tu sistema operativo, se hace una sola vez):

```bash
# macOS / Linux
python3 -m venv .venv && .venv/bin/python3 -m pip install -r requirements.txt && npm install
```
```powershell
# Windows (PowerShell o CMD)
python -m venv .venv; .venv\Scripts\python.exe -m pip install -r requirements.txt; npm install
```

> Si el repo ya trae una carpeta `.venv` armada (como este), `python -m venv
> .venv` la deja tal cual — no rompe nada, no hace falta saltearlo.

**Cada vez que quieras generar la presentación**, poné tu archivo de chats
(`.xlsx`) dentro de la carpeta `input/` y corré **un solo comando** (andá
desde cualquier sistema operativo, `node` funciona igual en todos):

```bash
node run.js input/TU_ARCHIVO.xlsx
```

Esto corre todo el pipeline de punta a punta y te avisa en qué paso está.
Si algo falla, te va a decir exactamente qué comando correr para
arreglarlo, no un error críptico.

<details>
<summary>¿Preferís correr cada paso a mano? (equivalente exacto de <code>run.js</code>)</summary>

**macOS / Linux:**
```bash
.venv/bin/python3 etl/01_extract.py input/TU_ARCHIVO.xlsx
.venv/bin/python3 etl/02_transform.py
.venv/bin/python3 etl/03_classify.py
.venv/bin/python3 etl/04_aggregate.py
.venv/bin/python3 etl/05_indicadores.py
node deck/build_deck.js
node deck/build_html.js
```

**Windows:**
```powershell
.venv\Scripts\python.exe etl\01_extract.py input\TU_ARCHIVO.xlsx
.venv\Scripts\python.exe etl\02_transform.py
.venv\Scripts\python.exe etl\03_classify.py
.venv\Scripts\python.exe etl\04_aggregate.py
.venv\Scripts\python.exe etl\05_indicadores.py
node deck/build_deck.js
node deck/build_html.js
```
</details>

Cuando termine, tenés el mismo resultado en dos formatos:

```
out/presentacion/deck_indicadores.pptx   — abrí con PowerPoint, Keynote o Google Slides
out/presentacion/reporte.html            — abrí con doble clic en cualquier navegador
```

`reporte.html` es un solo archivo autocontenido (no necesita internet ni
ninguna instalación) — sirve para compartirlo por chat/email a alguien que
no tiene PowerPoint, o para verlo rápido sin abrir ningún programa. Los dos
salen de los mismos datos, así que siempre van a mostrar los mismos números.

### "¿Y los hallazgos/insights escritos (no solo los gráficos)?"

Eso lo agrega un paso extra, que necesita que un agente de IA (Claude Code,
Copilot, etc.) lea un archivo de instrucciones y escriba un resumen. Si
estás usando un agente de IA para correr este repo, decile:

> *"Leé `06_insights_prompt.md` y hacé lo que dice"*

Va a leer los números reales y escribir `out/presentacion/hallazgos.json`.
Después volvés a correr `node deck/build_deck.js` y `node deck/build_html.js`
(no hace falta repetir todo el pipeline) y las dos versiones salen con los
hallazgos incluidos, al final.

### "Algo falló, ¿qué hago?"

- Corré los comandos **en el mismo orden** de arriba — cada paso necesita lo
  que dejó el anterior.
- Si un comando de Python tira un error de "módulo no encontrado", corré de
  nuevo `pip install -r requirements.txt` (ver nota sobre `pip` en la
  sección 2).
- Si no sabés qué significa un error, pegáselo tal cual a un agente de IA
  (Claude Code, ChatGPT, etc.) junto con este README — con eso alcanza para
  que lo resuelva.

### "Quiero ver que las slides se vean bien antes de mandarlo"

**macOS / Linux** (requiere `brew install libreoffice poppler` una vez):
```bash
soffice --headless --convert-to pdf --outdir out/presentacion out/presentacion/deck_indicadores.pptx
pdftoppm -png -r 100 out/presentacion/deck_indicadores.pdf out/presentacion/preview/slide
```

**Windows** (instalá LibreOffice desde libreoffice.org o `winget install
TheDocumentFoundation.LibreOffice`, y poppler con `choco install poppler`
o desde github.com/oschwartz10612/poppler-windows):
```powershell
& "C:\Program Files\LibreOffice\program\soffice.exe" --headless --convert-to pdf --outdir out\presentacion out\presentacion\deck_indicadores.pptx
& "C:\poppler\Library\bin\pdftoppm.exe" -png -r 100 out\presentacion\deck_indicadores.pdf out\presentacion\preview\slide
```

Esto genera una imagen `.png` por cada slide en `out/presentacion/preview/`
— las podés abrir una por una como fotos, sin necesidad de PowerPoint. Si
no querés instalar nada, también podés abrir el `.pptx` con PowerPoint/
Keynote/Google Slides y revisar cada slide ahí directamente.

**A partir de acá, el resto del documento es para quien quiera entender el
"por qué" o modificar el pipeline.**

---

## 1. Qué hace, en una frase

`input/*.xlsx` (mensajes de chat, un registro por mensaje) → 6 pasos
determinísticos en Python (`etl/00`-`etl/05`) → `out/agregados/*.json`
(números reales, chicos) → `out/presentacion/indicadores_slides.json` →
`deck/build_deck.js` arma el `.pptx` final. Un paso extra opcional (`06`, no
es código) le pide a un agente LLM que lea esos JSON y escriba hallazgos
narrativos.

## 2. Setup

**macOS / Linux:**
```bash
# entorno virtual (si no existe todavía)
python3 -m venv .venv

# Python (pandas, pyyaml, openpyxl)
.venv/bin/python3 -m pip install -r requirements.txt

# Node (pptxgenjs, para armar el .pptx)
npm install

# Para la verificación visual del deck (opcional pero recomendado)
brew install libreoffice poppler   # da `soffice` y `pdftoppm`
```

**Windows:**
```powershell
# entorno virtual (si no existe todavía)
python -m venv .venv

# Python (pandas, pyyaml, openpyxl)
.venv\Scripts\python.exe -m pip install -r requirements.txt

# Node (pptxgenjs, para armar el .pptx)
npm install

# Para la verificación visual del deck (opcional pero recomendado)
winget install TheDocumentFoundation.LibreOffice
choco install poppler   # o descargalo de github.com/oschwartz10612/poppler-windows
```

> **Nota sobre `.venv`:** el entorno se creó originalmente en otra ruta y el
> script `pip` quedó con un shebang absoluto roto. Si `.venv/bin/pip install
> X` falla, usá `.venv/bin/python3 -m pip install X` en su lugar — el
> intérprete anda perfecto, solo el wrapper de `pip` tiene la ruta vieja.

## 3. Formato de entrada esperado

El pipeline lee **un archivo por fila-mensaje** (no por conversación), en
`.xlsx` (preferido) o `.csv` (`;` como separador, encoding `utf-8-sig`),
puesto en `input/`. Columnas que el pipeline usa (deben existir con estos
nombres exactos):

| Columna | Tipo | Qué es |
|---|---|---|
| `msg_id` | int | ID único de mensaje (se renombra a `_id`) |
| `msg_date` | fecha | timestamp del mensaje |
| `msg_source` | texto | cuenta que originó el mensaje (bot o agente) |
| `msg_channel` | texto | `whatsapp` / `instagram` / `facebook` |
| `id_channel` | **texto, no numérico** | identificador de contacto — en WhatsApp es el teléfono real; en Instagram/Facebook es un ID de cuenta interno, NO un teléfono. **Crítico**: si se exporta como número desde Excel, valores grandes se truncan a notación científica y se pierde precisión — exportar siempre como texto/xlsx, no como CSV con la columna numérica. |
| `direccion` | 0/1 | 0 = mensaje del agente, 1 = mensaje del cliente |
| `reply_msg_id` | int, opcional | a qué mensaje responde |
| `note` | 0/1 | 1 = nota interna, no visible para el cliente |
| `template` | 0/1 | 1 = mensaje de plantilla |
| `automatic` | 0/1 | 1 = mensaje automático (bot) |
| `type` | texto | el pipeline solo procesa `type == "text"` |
| `text` | texto | contenido del mensaje |
| `conversation_id` | int | agrupa mensajes en una conversación |
| `conversacion_date`, `conversacion_date_taken`, `conversacion_date_first_answer` | fecha | timestamps de conversación |
| `time_first_answer`, `time_prom`, `time_total`, `time_espera_total`, `time_espera_prom`, `time_gestion`, `time_gestion_total` | numérico | tiempos en segundos, calculados por el sistema origen |
| `nps` | numérico, opcional | puntaje de encuesta (0/5/10) |
| `obs` | texto, opcional | casi siempre vacío |
| `conversation_category` | texto | categoría del sistema (Ventas, Autofinalizaciones, etc.) |
| `conversation_state` | **texto libre** | estado tipeado por el agente — 138 valores distintos vistos en un mes, no está normalizado. Acá vive la señal de "Venta concretada". |
| `user_nombre`, `user_mail` | texto | agente que atendió (última interacción) |

Si el esquema de origen cambia (columnas renombradas, nuevas, etc.), el
punto de ajuste es `DTYPES`/`DATE_COLS` en `etl/01_extract.py`.

## 4. Cómo correr el pipeline completo

Todos los scripts resuelven sus propias rutas relativas a la raíz del repo
(vía `Path(__file__).resolve().parent.parent`), así que se pueden invocar
desde cualquier directorio de trabajo — no hace falta `cd` a ningún lado.

La forma más simple es un solo comando (ver sección 0):
```bash
node run.js input/chats-updated.xlsx   # o: npm run pipeline -- input/chats-updated.xlsx
```

Eso corre, en orden, exactamente esto:

```bash
# 1. cargar el export (xlsx o csv) a parquet
.venv/bin/python3 etl/01_extract.py input/chats-updated.xlsx

# 2. mensaje -> conversación (limpia teléfono, país, extrae señales de texto)
.venv/bin/python3 etl/02_transform.py

# 3. clasifica (taxonomía + reglas), agrega venta_concretada, fase, etc.
.venv/bin/python3 etl/03_classify.py

# 4. agrega todo a JSON chicos (esto es lo único "liviano" del pipeline)
.venv/bin/python3 etl/04_aggregate.py

# 5. arma el JSON de slides (solo indicadores con dato real, con estilo/gráfico ya resuelto)
.venv/bin/python3 etl/05_indicadores.py

# 6. arma el .pptx y el .html (mismo dato, dos formatos)
node deck/build_deck.js   # o: npm run build-deck
node deck/build_html.js   # o: npm run build-html
```

Cada paso lee lo que dejó el anterior — no hace falta pasar nada por
argumentos salvo el archivo de entrada en el paso 1. Si un paso falla porque
falta lo que dejó el anterior, el mensaje de error te dice exactamente qué
comando correr (ver `etl/_util.py`).

### Paso 0 (una sola vez, o si la taxonomía no cubre bien casos nuevos)

```bash
.venv/bin/python3 etl/00_bootstrap_taxonomia.py
# -> out/muestra_para_taxonomia.json (muestra chica de mensajes reales)
# Pegás ese JSON en un chat con un LLM, le pedís reglas de regex, y las
# escribís/ampliás a mano en config/taxonomias.yaml. Una vez conforme, se
# congela — etl/03_classify.py la aplica sin volver a necesitar un LLM.
```

### Paso 6 (opcional, requiere un agente LLM — no es un script)

`06_insights_prompt.md` tiene las instrucciones completas. Cualquier agente
de código (Claude Code, Copilot, opencode, etc.) que lo lea puede escribir
`out/presentacion/hallazgos.json` con hallazgos narrativos (ej. "qué país
abandona más"), citando la fuente de cada uno. Si ese archivo no existe,
`node deck/build_deck.js` arma el deck igual, sin esas slides.

### Verificación visual del deck (recomendado después de tocar `etl/05`/`deck/`)

No alcanza con que `build_deck.js` no tire error — hay que mirar las slides
(comandos por sistema operativo en la sección 0, "Quiero ver que las slides
se vean bien"). Si vas a tocar `deck/render_engine.js` o escribir un motor
de render nuevo, leé primero
**[`skills/generar-presentacion-pptx/SKILL.md`](skills/generar-presentacion-pptx/SKILL.md)**
— documenta las reglas de contraste/layout/orden de ejes que evitan los
bugs más comunes de texto y gráficos superpuestos.

## 5. Estructura del repo

```
run.js                         corre TODO el pipeline (pasos 1-6) en un solo comando,
                               cross-platform — ver sección 0/4

etl/                          los pasos del pipeline, en orden numérico
  _util.py                    helper compartido: mensajes de error entendibles cuando
                              falta el archivo que debería haber dejado el paso anterior
  00_bootstrap_taxonomia.py   paso 0 — saca muestra para armar taxonomías (LLM, una vez)
  00b_explorar.py             exploratorio, NO productivo — valida hipótesis sobre el dato
                               crudo antes de escribir reglas definitivas (cachea a parquet)
  01_extract.py                paso 1 — xlsx/csv -> data/01_raw.parquet
  02_transform.py               paso 2 — mensaje -> conversación
  03_classify.py                paso 3 — aplica taxonomía + reglas de negocio
  04_aggregate.py               paso 4 — data/03... -> out/agregados/*.json
  05_indicadores.py             paso 5 — agregados -> out/presentacion/indicadores_slides.json

06_insights_prompt.md         paso 6 — prompt para que un LLM escriba hallazgos.json

config/
  taxonomias.yaml            ÚNICA fuente de verdad de reglas de clasificación
                              (intención, fase del journey, marca, categoría de
                              producto, fricciones, reclamos, etc.)

deck/
  build_deck.js               ensambla el .pptx a partir de indicadores_slides.json
  build_html.js                ensambla el .html (mismo dato, un solo archivo
                              autocontenido, sin librerías externas) — página única
                              scrolleable, no slide-por-slide
  render_engine.js            motor de render reusable (pptxgenjs) — tema oscuro,
                              tipos de slide (KPI, gráfico, tabla, hallazgo, etc.)

skills/
  generar-presentacion-pptx/
    SKILL.md                  reglas de layout/contraste/orden de ejes para armar
                              cualquier deck de datos sin texto/gráficos superpuestos
                              — agnóstico de este repo, útil para cualquier proyecto

input/                        archivos de origen crudos (xlsx/csv) — no se procesan
                              in-place, etl/01_extract.py los lee y no los modifica

data/                         parquet intermedios (NO se sube a ningún chat/LLM,
                              son el dato crudo/semi-crudo completo)
  01_raw.parquet
  02_conversaciones.parquet
  03_clasificadas.parquet

out/
  agregados/*.json            números reales, chicos — esto sí es seguro de compartir
  presentacion/
    indicadores_slides.json   slides con dato real, listas para render
    hallazgos.json            (opcional) hallazgos narrativos del paso 06
    deck_indicadores.pptx     el entregable, versión PowerPoint
    reporte.html               el entregable, versión navegador (mismo dato)
    preview/*.png             capturas de QA visual (regenerable, no es fuente)
  exploracion/                salidas de etl/00b_explorar.py (hallazgos ad-hoc, cache)

indicadores.md                 el pedido original: qué indicadores se necesitan
archive/                       código/artefactos superados, no se usan (ver abajo)
```

### `archive/` — qué hay y por qué no se usa

- `pipeline_analisis_sac.py`: versión monolítica original, reemplazada por
  el pipeline modular `etl/00`-`etl/05`.
- `prompt_reconstruido_nissei_sac (1).md`: el spec original de una deck de
  106 slides con copy escrito a mano — reemplazado por `indicadores.md` +
  el enfoque de "solo lo que tiene dato real" (ver sección 6).
- `taxonomias_root_stale.yaml`: copia vieja de `config/taxonomias.yaml`
  desactualizada, no la lee ningún script.
- `out_legacy/`: salidas del enfoque de 106 slides (`copy/`, `deck.pptx`,
  `muestra_sin_clasificar.json`) — huérfanas, el pipeline actual no las lee
  ni las escribe.

## 6. Filosofía del proyecto (importante para extenderlo)

- **Determinístico primero, LLM solo donde hace falta criterio.** Los pasos
  `01`-`05` son mecánicos: mismo input → mismo output, siempre, sin LLM. El
  único paso que necesita lenguaje natural es el `06` (escribir hallazgos),
  y está aislado a propósito — nunca ve el CSV crudo, solo los JSON ya
  calculados.
- **Nunca inventar un número.** Si `indicadores.md` pide algo que este CSV
  no permite calcular (ej. revenue real, sin tabla de pedidos), no se
  fabrica una estimación disfrazada de dato — se documenta como omitido en
  `out/agregados/00_limitaciones_dataset.json`, o se calcula como **proxy
  explícitamente marcado como tal** (ver siguiente punto).
- **Piso vs. techo, siempre aclarado.** Varios indicadores son proxies que
  subestiman la realidad (ej. `venta_concretada` depende de que el agente
  tipifique bien el estado). Esos JSON traen un campo de advertencia
  explícito — al construir una slide o un hallazgo nuevo sobre un proxy,
  hay que arrastrar esa advertencia, no solo el número.
- **Todo dato derivado por texto está marcado como tal.** `categoria_producto`,
  `marca`, `productos_mencionados_cliente`, etc. son aproximaciones por
  palabra clave o por un vocabulario derivado del propio catálogo que
  Nissei cotiza en el chat — nunca un catálogo externo. Cada JSON que los
  usa trae una `nota` explicando el método.
- **Verificación visual real, no solo "no tiró error".** `build_deck.js`
  genera un `.pptx` real con gráficos nativos de pptxgenjs — la única forma
  confiable de saber si una slide se ve bien es rasterizarla y mirarla (ver
  sección 4).

## 7. Glosario rápido

- **FCR** (First Contact Resolution): % de conversaciones donde el cliente
  no vuelve a escribir en 24h — proxy de que se resolvió en el primer
  contacto.
- **SLA** (Service Level Agreement): acá, tiempo hasta la primera respuesta
  al cliente. "Bruto" = sin filtrar horario; "hábil" = solo horario 8-22h
  asumido (no confirmado con el negocio).
- **SKU** (Stock Keeping Unit): código interno de producto. Se detecta por
  patrón `Ref: NNNN` que el cliente pega del sitio, o por cotización inline
  del agente — no es un catálogo real.
- **B2B / "Nissei Empresas"**: canal corporativo aparte de retail, detectado
  por el saludo del agente — equipo de ventas dedicado, conversión ~8x más
  alta que retail.
- **Piso / techo**: cuando un indicador subestima la realidad (piso) o
  sobreestima (techo) por cómo se construye el proxy — ver sección 6.

## 8. Preguntas frecuentes

**¿Dónde está el número X?** → `out/agregados/*.json`, cada archivo trae una
`nota` con la metodología. `out/presentacion/indicadores_slides.json` tiene
la versión ya lista para slide, con el campo `fuente` apuntando al agregado
de origen.

**¿Cómo agrego un indicador nuevo?** Calculalo en `etl/04_aggregate.py`
(nuevo `guardar("nombre", {...})`), agregá la slide correspondiente en
`etl/05_indicadores.py`, corré `etl/05` + `node deck/build_deck.js`,
verificá visualmente (sección 4).

**¿Cambió el Excel de origen (nuevo trimestre, mismo esquema)?** Poné el
archivo nuevo en `input/` y repetí el comando de la sección 4 desde el
paso 1.

**¿La taxonomía no clasifica bien casos nuevos?** Volvé al paso 0, ampliá
`config/taxonomias.yaml`, y re-corré desde el paso 3.
