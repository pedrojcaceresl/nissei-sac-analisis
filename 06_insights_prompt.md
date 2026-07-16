# Paso 06 — Hallazgos e Insights (requiere un agente LLM, no es un script)

Este paso NO es determinístico como 01-05 — por eso no es un `.py`. Es un
prompt para que lo ejecute un agente de código con acceso a este repo
(Claude Code, GitHub Copilot, opencode, o cualquier otro). No importa qué
modelo lo corra: las instrucciones y el criterio de calidad son los mismos.

## Cuándo correr esto

Después de `etl/05_indicadores.py`, que ya generó
`out/presentacion/indicadores_slides.json` con 31 slides de datos reales
(KPIs, gráficos, tablas). Ese JSON tiene los números — pero `indicadores.md`
también pide una sección de **"Información para Insights"**: hallazgos
narrativos tipo informe (participación comercial, países críticos, horarios
de mayor demanda, oportunidades de automatización, etc.). Esos hallazgos
requieren leer los números y sacar una conclusión en lenguaje natural — es
el único paso de todo el pipeline que necesita criterio, no cálculo.

## Qué tenés que hacer

1. Leé `out/presentacion/indicadores_slides.json` completo (los slides
   con sus `data`, `insight`, `fuente`).
2. Si necesitás más detalle del que trae una slide, leé el JSON de origen
   correspondiente en `out/agregados/<fuente>.json` — cada slide trae su
   campo `fuente` apuntando al archivo exacto.
3. Escribí entre 6 y 9 hallazgos (tarjetas cortas: título + 2-4 líneas de
   texto) cubriendo, como mínimo, estos temas de `indicadores.md` (sección
   "Información para Insights"):
   - Participación de conversaciones comerciales (categoría "Ventas" +
     variantes, sobre el total).
   - Países con mayor volumen.
   - Países con mayor abandono (ojo: no es necesariamente el mismo país
     que el de mayor volumen — leé el dato, no asumas).
   - Horarios críticos (picos de demanda, y si hay algo llamativo como un
     valle entre dos picos, decilo).
   - Oportunidades de automatización (bot vs. escalado a humano, fricciones,
     motivos de contacto más repetitivos que podrían resolverse sin agente).
   - Principales motivos de contacto.
   - Si el dato da para algo más (recurrencia de clientes, conversión con
     su advertencia de piso/techo, menciones de competencia), sumalo — pero
     no fuerces un hallazgo si el número no dice nada interesante.

## Reglas de honestidad (las mismas que se usaron en todo el pipeline)

Esto es lo más importante del prompt, más que el formato de salida:

- **Cada hallazgo tiene que poder señalarse a un campo concreto de un JSON
  de `out/agregados/` o `out/presentacion/indicadores_slides.json`.** Si no
  podés señalar el número exacto, no lo escribas.
- **No inventes causas.** Podés describir un patrón ("el abandono en Brasil
  es 3,9% contra 0% en Paraguay") pero no expliques por qué sin evidencia
  ("probablemente porque..." está prohibido salvo que el dato mismo lo
  sugiera de forma directa, ej. un estado del sistema que lo confirme).
- **Repetí las advertencias de metodología cuando el hallazgo las toca.**
  Ejemplos ya establecidos en este proyecto que hay que respetar:
  - `venta_concretada` (3,38%) es un PISO, no el número real de conversión
    — ver `101_conversion.json.advertencia_piso_no_techo`.
  - El horario hábil (8-22h) es un supuesto no confirmado con el negocio.
  - `clientes_unicos`/recurrencia solo cubren WhatsApp, no Instagram/Facebook.
  - `abandono_pct` es un proxy (estado contiene "Sin Respuesta"), no abandono
    medido directamente.
  Si un hallazgo se apoya en uno de estos números, sumá la advertencia en
  una frase corta, no la omitas por prolijidad.
- **No conviertas un piso en un techo.** Si el dato subestima algo (como
  venta_concretada), el hallazgo tiene que decir "al menos X%", no "X%".
- **No completes vacíos con sentido común de industria.** Si `indicadores.md`
  pide algo que no está en los agregados (ej. revenue perdido, tiempo entre
  conversación y pedido), no lo inventes acá tampoco — eso ya quedó
  documentado como omitido en `00_limitaciones_dataset.json` y en el campo
  `omitidas` de `indicadores_slides.json`. Este paso solo trabaja con lo que
  SÍ hay.

## Formato de salida

Escribir `out/presentacion/hallazgos.json` con esta forma exacta:

```json
{
  "hallazgos": [
    {
      "titulo": "Título corto (4-8 palabras)",
      "texto": "2-4 líneas. Número concreto + de dónde sale + advertencia si aplica.",
      "fuente": "nombre_del_archivo_de_origen (sin out/agregados/ ni .json)"
    }
  ]
}
```

- `color` es opcional por tarjeta (hex sin `#`, ej. `"FF6B4A"` para alertar
  algo negativo como abandono alto) — si no se pone, `build_deck.js` usa el
  color de tarjeta por defecto del tema oscuro.
- El campo `fuente` es obligatorio — es lo que hace auditable cada hallazgo
  (mismo criterio que ya usa cada slide de `etl/05_indicadores.py`).

## Después de escribir el archivo

Correr `node deck/build_deck.js` de nuevo — ya está preparado para leer
`out/presentacion/hallazgos.json` si existe (si no existe, el deck se genera
igual, sin esas slides, no rompe nada) y agregar **una slide por hallazgo**
al final del deck (usando `renderHallazgoUnico` de `deck/render_engine.js` —
letra grande, una tarjeta grande por slide, no una grilla chica).
