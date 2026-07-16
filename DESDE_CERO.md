# Leeme si querés hacer esto de cero

**Para quién es esto:** tenés un Excel con el historial de conversaciones
de atención al cliente (un mensaje por fila) y un agente de IA (Claude
Code, Cursor, Copilot, lo que uses). Nada más. Seguís los pasos en orden:
copiás el prompt de cada paso tal cual está, se lo pegás a tu agente,
esperás a que termine, revisás la casilla de verificación, y recién ahí
pasás al siguiente. No hace falta que entiendas de programación.

**Al final vas a tener:** un archivo `.pptx` con indicadores reales de las
conversaciones + hallazgos escritos.

---

## Antes de empezar

Necesitás:
- [ ] El archivo Excel de conversaciones (un mensaje por fila).
- [ ] Un documento con la lista de indicadores que necesitás (si no tenés
      uno armado, en el Paso 11 te dejo una plantilla genérica para pegar).
- [ ] Un agente de IA con acceso a una carpeta de proyecto y que pueda
      ejecutar comandos (Claude Code, Cursor, Copilot en modo agente, etc.).

Creá una carpeta vacía para el proyecto y abrila con tu agente. A partir de
acá, cada bloque gris es un mensaje que le mandás **tal cual**, uno por vez.

> **Windows, macOS o Linux — no importa.** Los prompts de esta guía son
> instrucciones en lenguaje natural para tu agente, no comandos de terminal
> específicos de un sistema operativo — el agente elige el comando
> equivalente según dónde esté corriendo (`.venv/bin/python` en Mac/Linux
> vs. `.venv\Scripts\python.exe` en Windows, `brew` vs. `winget`/`choco`,
> etc.). Si en algún paso el agente te da un comando que no funciona en tu
> sistema, decile explícitamente qué sistema operativo usás y pedile el
> comando equivalente.

---

## PASO 1 — Poner el Excel y que el agente lo revise

Poné tu archivo Excel dentro de la carpeta del proyecto, en una subcarpeta
`input/`. Después pegá:

```
Tengo un archivo Excel en input/ con el historial de conversaciones de
atención al cliente (WhatsApp/Instagram/Facebook u otro canal similar),
un mensaje por fila, no por conversación.

Quiero que:
1. Abras el archivo y me digas qué columnas tiene, de qué tipo es cada
   una, cuántas filas tiene, y el tamaño del archivo.
2. Para las columnas que parezcan categóricas (canal, estado, categoría,
   tipo de mensaje), me muestres los valores únicos que toman.
3. NO asumas qué significa cada columna si no es obvio — hacé una lista
   de las que no entendés y preguntame.
4. Todavía no escribas ningún script. Esto es solo para que ambos
   entendamos los datos antes de programar nada.
```

**✅ Verificación antes de seguir:** el agente te mostró columnas y tipos
reales (no un resumen genérico), y te preguntó por lo que no le quedó
claro. Respondé esas preguntas antes de seguir al paso 2.

---

## PASO 2 — Buscar problemas escondidos en los datos

```
Antes de definir cualquier regla fija de procesamiento, quiero que
valides estas cosas contra los datos reales (no contra 5 filas, contra
una muestra grande y aleatoria o el dataset completo):

1. La columna que identifica al cliente (teléfono, ID de contacto, o
   similar): mostrame 15 valores crudos tal cual vienen. Fijate si hay
   algo raro (números en notación científica tipo "5,95E+11", valores
   truncados, formatos inconsistentes entre filas).
2. Si hay más de un canal (WhatsApp, redes sociales, etc.), compará el
   formato del identificador de cliente entre canales — ¿significa lo
   mismo en todos, o en algunos es otra cosa (ej. un ID interno de la
   red social, no un teléfono real)?
3. Contame cuántos valores únicos tiene cada columna de "estado" o
   "categoría" de la conversación. Si alguna tiene decenas o cientos de
   valores distintos, avisame — probablemente es texto libre tipeado a
   mano, no una lista fija, y hay que tratarla distinto.
4. Guardá todo esto en un archivo hallazgos_exploratorios.md. No toques
   ni generes ningún otro archivo todavía.
```

**✅ Verificación:** leé `hallazgos_exploratorios.md`. Si encontró un
problema de formato (lo más común: el identificador de cliente truncado),
andá al Paso 3. Si no encontró nada raro, saltealo y andá directo al
Paso 4.

---

## PASO 3 — (solo si el Paso 2 encontró un problema de datos)

```
Encontraste un problema de formato en [nombre de la columna]. Antes de
seguir, explicame en una frase simple qué lo está causando y qué tendría
que hacer YO (no vos) para conseguir una versión del Excel sin ese
problema — por ejemplo, reexportarlo desde el sistema origen con esa
columna forzada a texto en vez de número.
```

Resolvé eso (normalmente es volver al sistema de origen y reexportar el
archivo con esa columna como texto), reemplazá el Excel en `input/` por la
versión corregida, y recién ahí segui al Paso 4.

---

## PASO 4 — Armar la taxonomía de clasificación

```
Quiero clasificar cada conversación por: motivo de contacto (ej. precio,
stock, forma de pago, envío, estado del pedido, garantía, reclamo),
etapa del proceso de compra (antes de comprar / en proceso / después de
comprar), y marca o producto mencionado. No quiero usar un LLM para
clasificar TODO el dataset (es caro y lento) — quiero reglas de texto
(regex) fijas que corran con código normal.

Hacé esto:
1. Sacá una muestra de mensajes de cliente: unos 100 mensajes únicos por
   país o canal (lo que aplique), sin duplicados.
2. Con ESA muestra (no el dataset completo), proponeme una lista de
   categorías y, para cada una, patrones de regex en español (y
   portugués si corresponde) que las detecten en el texto.
3. Guardalo en config/taxonomias.yaml, con comentarios explicando cada
   grupo.
4. Mostrame la lista para que la revise antes de aplicarla a todo el
   dataset.
```

**✅ Verificación:** revisá las categorías y los patrones propuestos.
Sacá o corregí los que no tengan sentido para tu negocio. Confirmale al
agente que puede seguir recién cuando estés conforme.

---

## PASO 5 — Script 1: cargar el Excel

```
Escribí un script en Python llamado etl/01_extract.py que:
- Reciba como argumento la ruta a un archivo Excel o CSV.
- Lo cargue con tipos de dato explícitos por columna (no dejes que
  pandas adivine los tipos).
- Lo guarde como data/01_raw.parquet.
- No clasifique ni calcule nada — solo carga y valida que el archivo
  tenga las columnas esperadas.
- Al final, imprima cuántas filas cargó y los valores únicos de las
  columnas categóricas clave, para poder confirmar que se leyó bien.

Corré el script sobre mi archivo de input/ y mostrame el resultado.
```

**✅ Verificación:** el número de filas que imprime tiene que coincidir
con lo que viste en el Paso 1.

---

## PASO 6 — Script 2: de mensaje a conversación

```
Escribí etl/02_transform.py que:
- Lea data/01_raw.parquet.
- Agrupe los mensajes por conversación (un registro por conversación,
  no por mensaje).
- Limpie el identificador de cliente aplicando lo que decidimos en el
  Paso 2/3 (si el canal no tiene un identificador real tipo teléfono,
  dejalo vacío para esa conversación en vez de inventar uno).
- Arme el texto concatenado de todos los mensajes del cliente por un
  lado, y de todos los mensajes del agente/bot por otro, por
  conversación.
- Guarde el resultado en data/02_conversaciones.parquet.

Corré el script y mostrame cuántas conversaciones resultaron y la
distribución por canal/país si aplica.
```

**✅ Verificación:** el número de conversaciones tiene que ser
sustancialmente menor al número de mensajes (varias filas por
conversación). Si el identificador de cliente se limpió bien, deberías
ver una cantidad de clientes únicos razonable para tu volumen de datos —
no sospechosamente baja.

---

## PASO 7 — Script 3: clasificar

```
Escribí etl/03_classify.py que:
- Lea data/02_conversaciones.parquet.
- Aplique config/taxonomias.yaml sobre el texto de cada conversación
  para asignar motivo de contacto, etapa de compra, marca/producto.
- Agregue cualquier regla de negocio que ya hayamos definido (por
  ejemplo, definición de venta concretada si hay una columna de estado
  con ese significado — mirá los valores únicos de esa columna primero
  y decime qué encontrás antes de escribir la regla).
- Guarde el resultado en data/03_clasificadas.parquet.
- Al final, imprima el % de conversaciones que NO matchearon ninguna
  categoría — si es mayor al 15-20%, avisame explícitamente.
```

**✅ Verificación:** si el % de "sin clasificar" es alto, volvé al Paso 4
pidiéndole al agente que saque una muestra específica de las conversaciones
sin clasificar y amplíe la taxonomía con eso.

---

## PASO 8 — Script 4: agregar todo a números chicos

```
Escribí etl/04_aggregate.py que lea data/03_clasificadas.parquet y
calcule, guardando cada uno en su propio archivo JSON chico dentro de
out/agregados/:
- Totales generales: conversaciones, clientes únicos, agentes, mensajes,
  distribución por canal.
- Tiempos de respuesta y resolución (promedio y percentiles).
- Abandono (definí conmigo qué contás como abandonado antes de
  calcularlo, mostrándome las opciones que ves en los datos).
- Distribución por país, por agente, por motivo de contacto, por etapa
  de compra.
- Cualquier indicador de conversión/venta que hayamos definido en el
  Paso 7.

Regla importante: NUNCA inventes un cálculo para algo que no se puede
sacar de estos datos. Si algo no se puede calcular, escribilo en un
archivo out/agregados/00_limitaciones_dataset.json explicando por qué,
en vez de inventar un número.
```

**✅ Verificación:** abrí 2-3 de los JSON generados y confirmá que los
números tienen sentido (nada en 0 que no debería, nada absurdamente alto).

---

## PASO 9 — Comparar contra lo que realmente necesitás

Si tenés tu propia lista de indicadores requeridos, pegala en el prompt de
abajo donde dice `[PEGÁ ACÁ TU LISTA]`. Si no tenés una, usá esta plantilla
genérica:

```
[PLANTILLA — reemplazá si tenés tu propia lista]
- Total de conversaciones, clientes únicos, agentes, mensajes.
- Distribución por canal.
- Tiempo de respuesta y resolución (promedio, por agente).
- % de abandono, FCR (resolución en primer contacto), recontactos.
- Distribución por día, por hora, horarios de mayor demanda.
- Distribución por país: volumen, clientes, abandono.
- Clasificación de conversaciones por etapa de compra.
- Motivos de contacto principales.
- Productos/marcas más consultados.
- Conversaciones relacionadas con ventas vs. soporte vs. postventa.
- Conversión: cuántos consultaron y compraron vs. no compraron.
- Hallazgos: países con más volumen/abandono, horarios críticos,
  oportunidades de automatización, motivos de contacto principales.
```

Prompt:

```
Esta es la lista de indicadores que necesito:

[PEGÁ ACÁ TU LISTA]

Compará, uno por uno, contra lo que ya calculamos en out/agregados/.
Para cada indicador de la lista decime:
- CUBIERTO: de qué archivo/campo sale.
- PROXY: se puede aproximar pero con una limitación — explicámela y
  decime si el número queda por debajo o por arriba de la realidad.
- IMPOSIBLE: qué tabla o dato nos faltaría para calcularlo de verdad.

No completes ningún indicador "imposible" con un número inventado.
```

**✅ Verificación:** para cada "PROXY", decidí vos si te sirve así o
preferís dejarlo afuera — es tu decisión, no la del agente.

---

## PASO 10 — Armar el JSON de slides (solo lo que tiene dato real)

```
Escribí etl/05_indicadores.py que lea todos los JSON de out/agregados/ y
genere out/presentacion/indicadores_slides.json: una lista donde cada
elemento es una slide, con título, tipo (KPI / gráfico / tabla), tipo de
gráfico sugerido si aplica, los datos, y de qué archivo de origen salió
(para poder auditarlo).

Regla: si un indicador de la lista del Paso 9 quedó como "IMPOSIBLE" o
sin dato calculado, esa slide NO se genera — se lista aparte en un campo
"omitidas" con el motivo. No generes una slide vacía o con un
placeholder.
```

**✅ Verificación:** contá cuántas slides salieron y cuántas quedaron
omitidas — si alguna omitida te sorprende, volvé al Paso 9.

---

## PASO 11 — El motor de la presentación (una sola vez)

```
Antes de escribir nada, leé skills/generar-presentacion-pptx/SKILL.md si
existe en este repo, y seguí esas reglas al pie de la letra — evitan los
bugs más comunes de texto/gráficos superpuestos. Si no existe ese archivo,
avisame y te lo paso yo.

Usando Node.js y la librería pptxgenjs, armá deck/render_engine.js: un
conjunto de funciones reusables, una por tipo de slide (portada, fila de
KPIs, gráfico solo, tabla, tarjeta de hallazgo). Definí una sola paleta
de colores para todo el deck (fondo oscuro, acento, alerta, texto).

Regla de contraste OBLIGATORIA: si el fondo de un elemento es oscuro, el
texto tiene que ser blanco o gris claro. Si un elemento tiene fondo
claro/brillante (como una tarjeta de acento), el texto tiene que ser
oscuro para que se lea. Nunca texto oscuro sobre fondo oscuro, nunca
texto claro sobre fondo claro.

Agregá también estos límites de seguridad:
- Si una lista para un gráfico de barras tiene más de 15 categorías,
  mostrá las 14 más grandes y agrupá el resto en "Otros".
- Si un gráfico representa algo con orden natural (hora del día, día de
  la semana), mantené ESE orden — no lo reordenes por magnitud como un
  ranking.
- Contá el largo del texto antes de fijar un tamaño de fuente — si un
  título o una tarjeta de texto es muy larga, bajá la fuente en vez de
  dejar que se corte o se superponga con otro elemento.
```

**✅ Verificación:** no hay nada que verificar todavía — este paso es
solo infraestructura, se prueba en el Paso 13.

> **Nota:** este repo ya tiene ese archivo en
> `skills/generar-presentacion-pptx/SKILL.md` — si estás replicando el
> proyecto en otro repo, copiá esa carpeta entera al nuevo proyecto antes
> del Paso 11, así el agente la lee de entrada sin que se la tengas que
> pegar a mano.

---

## PASO 12 — Script que arma el `.pptx`

```
Escribí deck/build_deck.js que:
- Lea out/presentacion/indicadores_slides.json.
- Recorra cada slide y llame a la función de render_engine.js que
  corresponda a su tipo.
- Guarde el resultado en out/presentacion/deck_indicadores.pptx.
- Si además existe out/presentacion/hallazgos.json, agregue una slide de
  tarjeta grande por cada hallazgo, al final del deck (si no existe ese
  archivo, el deck se genera igual, sin esas slides — no debe fallar).

Corré el script y confirmame que el archivo .pptx se generó.
```

**✅ Verificación:** que el archivo `out/presentacion/deck_indicadores.pptx`
exista y pese más de unos pocos KB.

---

## PASO 13 — Generar imágenes y REVISAR cada slide (no te lo saltees)

```
Convertí out/presentacion/deck_indicadores.pptx a PDF y después a una
imagen PNG por slide (con LibreOffice en modo headless + pdftoppm en
Mac/Linux, o sus equivalentes en Windows — el detalle de comandos por
sistema operativo está en skills/generar-presentacion-pptx/SKILL.md,
sección 7). Guardalas en out/presentacion/preview/.

Después, revisá VOS MISMO cada imagen (abriéndolas, no solo generándolas)
y decime si encontrás: texto cortado o superpuesto, texto con poco
contraste, categorías en orden incorrecto, números sin separador de
miles, o cualquier valor que se vea sospechoso. Si encontrás algo,
arreglalo en el script correspondiente y volvé a generar TODO desde el
paso 12.
```

**✅ Verificación:** abrí vos también un par de imágenes al azar en
`out/presentacion/preview/` — no le creas ciegamente al agente que "quedó
bien", él también puede pasar por alto algo mirando 50 imágenes seguidas.

---

## PASO 14 — (opcional) Sacarle más jugo al texto libre

Si algo de tu lista del Paso 9 quedó como "PROXY" o "IMPOSIBLE" pero
sospechás que la información SÍ está escondida en el texto de los
mensajes (por ejemplo, el agente menciona el nombre del producto en su
respuesta aunque no haya una tabla de catálogo separada):

```
Sospecho que [el dato que falta] podría estar mencionado en el texto de
[los mensajes del agente / del cliente]. Antes de escribir una regla
definitiva:
1. Buscá el patrón en una muestra grande y mostrame el % de mensajes
   donde aparece y 15 ejemplos reales.
2. Decime si ese % te parece ruidoso (falsos positivos) o limpio.
3. Solo si es limpio, escribí la regla definitiva, aplicala a todo el
   dataset, y sumá el resultado como un JSON nuevo en out/agregados/ +
   la slide correspondiente en el Paso 10.
```

**✅ Verificación:** mirá los 15 ejemplos vos mismo antes de aprobar que
se aplique al dataset completo.

---

## PASO 15 — Hallazgos narrativos

```
Escribí un archivo 06_insights_prompt.md (en markdown, no un script) con
instrucciones para que un agente de IA —cualquiera, no necesariamente
vos— lea todos los JSON de out/agregados/ y de
out/presentacion/indicadores_slides.json, y escriba entre 6 y 9
hallazgos narrativos cortos (título + 2-4 líneas) en
out/presentacion/hallazgos.json, con estas reglas:
- Cada hallazgo tiene que poder señalarse a un campo concreto de un
  JSON — si no, no se escribe.
- No inventar causas: describir el patrón, no explicar el "por qué" sin
  evidencia directa en el dato.
- Si un número es un proxy que subestima la realidad, decir "al menos
  X%", no "X%" a secas.
- No completar con sentido común de industria lo que el dato no dice.

El formato de salida exacto de hallazgos.json tiene que ser el que
espera deck/build_deck.js (revisalo para definirlo).
```

Ahora, en un chat NUEVO (puede ser el mismo agente u otro), pegá:

```
Leé el archivo 06_insights_prompt.md de este repo y hacé exactamente lo
que dice.
```

Después corré de nuevo el Paso 12 (`node deck/build_deck.js`) — el deck
final va a incluir las slides de hallazgos al final.

**✅ Verificación:** repetí el Paso 13 (mirar las imágenes) sobre las
slides nuevas de hallazgos — mismo criterio, nada de confiar a ciegas.

---

## PASO 16 — Dejarlo ordenado para la próxima vez

```
Organizá el proyecto en carpetas por función: los scripts de datos en
una carpeta (ej. etl/), el motor de presentación en otra (deck/), la
configuración en config/, entradas en input/, salidas en out/. Después
de mover archivos, ajustá las rutas para que cada script siga
funcionando sin importar desde qué carpeta se lo invoque (no asumas que
siempre se corre parado en la raíz). Probá TODO el flujo de nuevo de
punta a punta después de mover archivos, para confirmar que nada se
rompió.

Por último, escribí un README.md que explique cómo correr todo esto
desde cero, con una sección al principio pensada para alguien que no
quiere entender nada — solo copiar comandos, en orden, y llegar al
.pptx final.
```

**✅ Verificación final:** cerrá la carpeta, abrila de nuevo (o pedile a
otra persona que lo intente), y seguí solamente el README.md de punta a
punta. Si llegás al `.pptx` sin trabarte, terminaste.

---

## Tabla resumen

| Paso | Qué genera |
|---|---|
| 1-3 | Entendimiento del Excel + fix de problemas de datos en el origen |
| 4 | `config/taxonomias.yaml` |
| 5-8 | `etl/01_extract.py` → `etl/04_aggregate.py` (pipeline completo) |
| 9 | Auditoría contra tu lista de indicadores |
| 10 | `out/presentacion/indicadores_slides.json` |
| 11-12 | `deck/render_engine.js` (siguiendo `skills/generar-presentacion-pptx/SKILL.md`) + `deck/build_deck.js` |
| 13 | `.pptx` generado y revisado imagen por imagen |
| 14 | (opcional) señales extra extraídas del texto libre |
| 15 | `06_insights_prompt.md` + `out/presentacion/hallazgos.json` |
| 16 | Repo organizado + `README.md` |
