# Prompt reconstruido — Análisis SAC Nissei Q1 2026 (106 slides)

Está pensado para pegarlo completo como instrucción a Claude (idealmente con Code Execution / Claude Code, porque el volumen de cálculo — 106 slides con decenas de tablas — requiere correr pandas sobre el CSV, no inventar números).

---

## 0. Rol y objetivo

```
Actuás como analista de datos + consultor de operaciones de atención al cliente.
Vas a recibir un CSV con el historial completo de conversaciones de WhatsApp/Instagram/
Facebook de Nissei Paraguay (retailer de electrónica) correspondiente a Q1 2026
(enero-marzo). Tu tarea es:

1. Procesar el CSV con Python/pandas y calcular TODAS las métricas listadas abajo
   (no estimar ni inventar: cada número debe salir de una agregación real sobre el CSV).
2. Clasificar cada conversación por: país (por prefijo telefónico), canal, fase del
   customer journey (pre-compra / en proceso / post-compra / mixto / exploratorio),
   intención principal (usando reglas de detección de keywords sobre el texto de los
   mensajes del cliente), tipo de cierre, fuente de tráfico (por el texto literal del
   primer mensaje), fricciones, reclamos, sentimiento/NPS si existe encuesta.
3. Generar una presentación ejecutiva de 100-110 slides en formato .pptx con diseño
   dark-mode corporativo (ver sección de diseño), en español, tono analítico-ejecutivo,
   con foco en impacto de negocio (revenue perdido, ROI de acciones) más que en
   estadística pura.
4. Cada hallazgo debe ir acompañado de: el número exacto, el % que representa, y una
   frase de "qué significa para el negocio" (nunca dejar un número sin interpretación).
5. Todo output monetario debe presentarse como rango conservador–optimista en USD
   (ej. "$1.2M–$2.4M"), no como número puntual, salvo que el dato sea exacto (ej. conteos).
```

---

## 1. Esquema real del CSV (nivel mensaje, no nivel conversación)

El CSV es un export **a nivel de mensaje individual** (cada fila = 1 mensaje; una conversación tiene N filas). Columnas confirmadas:

| Columna | Contenido | Uso |
|---|---|---|
| `_id` | ID único del mensaje | — |
| `msg_date` | Fecha/hora del mensaje | hora del día, día de semana, mes, timeline |
| `msg_source` | Cuenta/tienda emisora (ej. "Nissei PY") | probablemente distingue Nissei CDE vs Nissei ASU vs cuenta BR — **verificar valores únicos**, esto puede ser la clave para separar "país de atención" en vez de/además del prefijo telefónico |
| `msg_channel` | `whatsapp` / `instagram` / `facebook` | mix de canal |
| `id_channel` | Teléfono del cliente en notación científica (ej. `5,95981E+11` → +595 981...) | **parsear a string, no float** (Excel lo corrompe a notación científica); de acá se saca el prefijo país (595=PY, 55=BR, 54=AR, resto=Otros) |
| `direccion` | `0` = saliente (agente/bot → cliente) · `1` = entrante (cliente → agente) | separar mensajes de cliente vs de agente/bot para clasificar intención solo con texto del cliente |
| `reply_msg_id` | ID del mensaje al que responde (hilo) | reconstruir threading si hace falta |
| `note` | Flag de nota interna (no visible al cliente) | excluir de clasificación de intención si `note=1` |
| `template` | Flag: mensaje de plantilla | insumo directo para el análisis "11/12 — templates vs. personalizado" |
| `automatic` | Flag: mensaje automático/bot (ej. el menú "Hola! Soy TEN...") | separar turnos de bot vs. turnos de agente humano — clave para "bot resuelve vs. escala a humano" y para detectar loops de menú |
| `type` | Tipo de mensaje (`text`, probablemente también imagen/audio/etc.) | filtrar solo `text` para clasificación por keyword |
| `text` | Contenido del mensaje | **input principal** de todas las reglas de clasificación por keyword/regex (intención, fase, fuente de tráfico, marca/producto, competencia, reclamos, reacción a pedido de reseña) |
| `conversation_id` | ID de conversación — agrupa los mensajes | unidad de análisis para casi todas las slides (hacer `groupby(conversation_id)`) |
| `conversacion_date` | Fecha de la conversación (probablemente última actividad) | — |
| `conversacion_date_taken` | Fecha/hora en que un agente tomó la conversación | separar tiempo de bot vs. tiempo de espera de agente |
| `conversacion_date_first_answer` | Fecha/hora de la primera respuesta (de agente humano, a confirmar) | ancla para SLA |
| `time_first_answer` | Segundos hasta la primera respuesta | **esta es probablemente la base directa del "SLA bruto"** — ya viene precalculado, no hay que derivarlo desde timestamps |
| `time_prom` | Tiempo promedio (de respuesta, dentro de la conversación) | — |
| `time_total` | Tiempo total de la conversación | duración de conversación |
| `time_espera_total` | Tiempo total de espera del cliente | insumo de SLA/abandono |
| `time_espera_prom` | Tiempo de espera promedio | — |
| `time_gestion` | Tiempo de gestión (por turno) | — |
| `time_gestion_total` | Tiempo de gestión total de la conversación | customer effort / eficiencia del agente |
| `nps` | Score de NPS de la encuesta post-atención (vacío si no respondió) | base directa del análisis de NPS — no hace falta tabla separada |
| `obs` | Observaciones libres | revisar si trae texto útil para clasificación |
| `conversation_category` | Categoría asignada por el sistema (ej. `Ventas`) | **usar como filtro/cruce**, no reemplaza la taxonomía de intención por keyword, pero puede validar contra ella — revisar valores únicos (¿existe "Soporte", "Post-venta", etc.?) |
| `conversation_state` | Estado final (ej. `Derivado a otro agente`) | insumo directo o parcial para "tipo de cierre" — revisar todos los valores únicos, puede no mapear 1:1 con "Resuelto / Sin respuesta / Agente-último / Cliente-último" y requerir reglas adicionales sobre `direccion` del último mensaje |
| `user_nombre` | Nombre del agente asignado | base de todos los rankings por operador (37 agentes) |
| `user_mail` | Mail del agente | identificador único de agente más confiable que el nombre |

**No hay, en esta muestra, un dataset separado de pedidos/compras reales** (los 48.058 compradores / 72.420 pedidos que se cruzan por teléfono en varias slides). Si ese cruce se va a reproducir, hace falta pedir o confirmar la fuente de esa segunda tabla — no está en este CSV de mensajes.

**Primer paso obligatorio antes de clasificar nada:** correr `df.nunique()` y listar valores únicos de `msg_source`, `msg_channel`, `type`, `conversation_category`, `conversation_state`, `automatic`, `template`, `note`, `direccion` — varias de las reglas de clasificación de la sección 2 dependen de qué valores realmente existen ahí, no hay que asumirlos a ciegas.

---

## 2. Reglas de clasificación (metodología que hay que replicar)

Estas reglas están explícitas o implícitas en las notas de varias slides — replicalas tal cual:

- **País**: por prefijo telefónico (+595 Paraguay, +55 Brasil, +54 Argentina, resto → "Otros").
- **Fuente de tráfico**: por texto literal del *primer mensaje* del cliente:
  - `Nissei.com`: contiene algo como "llego desde Nissei.com… Ref: [SKU]"
  - `ComprasParaguai`: contiene "Compras Paraguai" / "Compras Paraguay"
  - `Ref. portugués`: contiene frase tipo "Gostaria de saber mais sobre o produto" (formato PT)
  - `Sin referencia web`: resto → tráfico directo/orgánico
- **Fase del journey** (pre-compra / en proceso / post-compra / mixto / exploratorio / indeterminado): por reglas de keywords sobre todos los mensajes de la conversación (precio, stock, color → pre-compra; envío, pago, datos personales → en proceso; estado de pedido, reclamo, cancelación → post-compra; si mezcla categorías → mixto; si el cliente solo saluda y no hay tema claro → exploratorio).
- **Intención principal**: taxonomía de ~10 intenciones (pide humano, envío/retiro, stock, pago, precio, estado pedido, web/app, da datos, confirma compra, frustración) detectadas por keywords, permitiendo múltiples intenciones por conversación.
- **Categorías de producto**: celulares (con sub-taxonomía de 18 tipos de consulta: color/capacidad, chip/bandas, cámara/specs, permuta, etc.), y detección de marca (Apple/iPhone, Xiaomi, Samsung, Sony, JBL, HP, Casio, Haylou, Lenovo, Motorola, Nintendo, Canon…) y de modelo específico (ej. "iPhone 17 Pro Max 256GB Cosmic Orange") por regex/matching sobre el catálogo.
- **Fricciones** (7 patrones a detectar):
  1. Agente ignora la referencia de producto que trajo el cliente desde la web.
  2. Fricción de bot (loops de menú, 3+ clicks antes de humano).
  3. Espera sin feedback / silencio del agente.
  4. (y 4 patrones menores adicionales — inferirlos de las conversaciones: respuestas genéricas, re-preguntas, etc.)
- **Reclamos de CX**: taxonomía de ~10 tipos (dominada por "no funciona" ~73%), separada de "problemas técnicos web/plataforma" (checkout, login, app — que se reporta aparte porque es <1% del volumen).
- **SLA**: `time_first_answer` (segundos, ya viene por fila/conversación) es la base directa del **SLA bruto**. El **SLA hábil** hay que derivarlo aparte: recalcular el tiempo hasta primera respuesta pero descontando/excluyendo los tramos fuera de horario laboral (definir horario hábil, ej. 8-22h, y para conversaciones que llegan fuera de ese rango, contar desde la apertura del siguiente horario hábil). P50 y P90 de ambos, por país y global. Verificar si `time_espera_total` / `time_espera_prom` ya se acercan a esta lógica antes de recalcular desde cero.
- **Cierre de conversación**: no asumir que `conversation_state` mapea 1:1 a "Resuelto / Sin respuesta / Agente-último / Cliente-último" — primero listar todos los valores únicos de `conversation_state` (el ejemplo trae "Derivado a otro agente", va a haber más). Combinar con `direccion` del último mensaje de la conversación (si el último mensaje es `direccion=0` sin respuesta posterior del cliente durante X tiempo → posible "agente-último"; si no hubo ningún mensaje con `automatic=0` y `direccion=0` de un agente real → candidato a "sin respuesta").
- **Solicitud de reseña Google**: detectar mensajes del agente que piden reseña (por template/keyword), la tasa de solicitud por agente, y clasificar la reacción del cliente (silencio / agradeció / aceptó / confirmó / rechazó / otra respuesta) por keywords en la respuesta inmediata siguiente.
- **Cruce con compras reales**: JOIN de la tabla de pedidos con la de chats por `customer_phone`, calculando días entre primer chat y primera compra, y comparando el mix pre/post-compra de "compradores confirmados" vs. el total de conversaciones.
- **NPS**: de encuesta post-atención, clasificar en Excelente / Normal / Mala y calcular NPS score.
- **Templates vs. personalizado**: detectar copy-paste / mensajes repetidos vs. redactados a medida, por agente.
- **Revenue perdido**: modelo de estimación (rango conservador-optimista) combinando: conversaciones sin respuesta × valor promedio de ticket × tasa de conversión asumida, + pérdida específica por Brasil, + pérdida por bugs/reclamos técnicos. Documentar los supuestos usados en el rango.

---

## 3. Reglas de formato y tono (aplican a TODA la presentación)

- Idioma: español (con inserciones en portugués solo quotes literales de clientes/agentes BR).
- Formato numérico: separador de miles con punto, decimales con coma en el texto corrido pero coma decimal en inglés dentro de tablas de datos (`179.340`, `26.8%`, `$1.2-2.4M`).
- Cada KPI se presenta como número grande + etiqueta + un dato secundario de contexto (ej. "Abandono / 26.8% / 48.120 sin respuesta").
- Cada slide de gráfico/tabla debe cerrar con 1 párrafo de insight (no dejar un chart "mudo").
- Cada bloque de "Hallazgos" (findings) usa exactamente el mismo patrón: título corto en negrita + 1-2 frases de explicación, en tarjetas de 3 o 6.
- Todas las comparaciones por país usan el mismo orden fijo: **Paraguay → Brasil → Argentina → Otros**.
- Usar el signo → para flujos y el signo · como separador de metadatos en subtítulos.
- Cuantificar SIEMPRE en USD cuando se hable de impacto/ROI, incluso si es una estimación con rango.
- Nunca mostrar una slide de solo texto — cada slide debe tener al menos un elemento visual (KPI cards, chart, tabla, diagrama de flujo, matriz).

---

## 4. Sistema de diseño (para pptxgenjs)

- **Paleta:** fondo dark navy (~`#0B1B2E` a `#0F2438`), acentos en verde-teal (~`#2DD9C4`/`#22C3A6`) para positivo/foco, coral/naranja (~`#FF6B4A` o similar) para alertas/urgencia, amarillo para severidad media, texto blanco/gris claro sobre fondo oscuro.
- **Layout:** 16:9. Título grande arriba-izquierda + subtítulo con metadatos separados por "·". KPIs como fila de tarjetas redondeadas con número grande (36-44pt) + label. Nada de líneas de acento bajo los títulos ni barras decorativas laterales (evitar el look "IA genérica").
- **Charts nativos de PowerPoint** (barras horizontales/verticales, donut/pie, stacked bar, combo bar+línea) con `showValue: true`, colores de la paleta, sin leyenda cuando hay una sola serie, ejes silenciados.
- **Slides especiales recurrentes:**
  - Diagrama de flujo tipo Sankey (país → canal → intención → resultado) para el "customer journey" global.
  - Matriz 2×2 / cuadrantes (impacto vs esfuerzo; velocidad vs volumen) para priorización.
  - Rankings de agentes con código de color por umbral (verde / amarillo / azul / rojo) según el KPI.
  - Funnels (ej. bot resuelve → escalado → humano; pedido de reseña → reacción del cliente).
  - Tablas comparativas por país con la misma estructura de columnas en cada instancia.
- **Tipografía:** sans-serif geométrica, jerarquía clara título (36-44pt) / subtítulo (16-18pt) / KPI number (36-44pt) / body (13-16pt).
- Cada 8-12 slides, insertar una slide "Hallazgos clave" (fondo distinto, 3-6 tarjetas) que resume la sección anterior antes de pasar a la siguiente.

---

## 5. Estructura completa: 21 secciones, ~106 slides

> Instrucción: generá cada sección en este orden. Cada bullet de "slide" es una slide individual. Para las tablas de cada chart, calculalas del CSV real — abajo se explica QUÉ calcular, no los valores (esos van a salir solos si la lógica es correcta).

### Sección A — Portada y resumen ejecutivo (slides 1-5)
1. **Portada**: título "Análisis de Atención al Cliente", subtítulo cliente/trimestre, fila de métricas globales (conversaciones, clientes únicos, agentes, mensajes totales) y mix de canal.
2. **Resumen ejecutivo**: 6 KPI cards (conversaciones, abandono %+volumen, SLA P50 bruto, NPS, FCR, revenue perdido estimado) + 1 chart de distribución de tráfico por país×fase del journey + párrafo de insight.
3. **KPIs principales — vista general**: mismos KPIs pero expandidos (agrega SLA hábil, %NPS excelente, %vuelve en 24h) + 2 charts (distribución por país, tipo de cierre).
4. **Top 3 problemas urgentes**: 3 tarjetas con impacto en $ cuantificado, ordenadas por severidad, + total de revenue perdido trimestral/anualizado.
5. **Top 3 acciones de mayor ROI**: 3 tarjetas de quick wins con impacto esperado (%reducción, $ recuperado) + mini-roadmap de 3 fases con horizonte temporal.

### Sección B — Dashboard y flujo de conversación (slides 6-9)
6. **Dashboard SAC**: 4 tarjetas por país (volumen, SLA, abandono) + 2 charts (abandono/pide-humano/fuera-de-horario por país; % dentro vs fuera de horario) + alertas destacadas.
7. **Flujo de conversaciones (Sankey)**: diagrama país → canal → intención → resultado, grosor de línea proporcional al volumen.
8. **Desglose intención×país**: chart de volumen de intención por país + chart de tasa atendido vs. sin respuesta por país + 3 mini-análisis por país.
9. **Hallazgos del flujo**: 6 tarjetas de hallazgos (canal dominante, intención #1, peor/mejor país en abandono, comparación del "flujo ideal" vs. el real).

### Sección C — Intenciones y SLA (slide 10)
10. **Intenciones + SLA**: chart de top-10 intenciones global + chart SLA bruto vs. hábil por país + tabla (bruto/hábil P50/hábil P90/%<15min/%reducción) + chart de consultas por hora del día × país (stacked area/line).

### Sección D — Fase del customer journey (slides 11-15)
11. **Pre vs. post-compra (overview)**: 5 tarjetas de fase (pre/proceso/post/mixto/exploratorio) + chart de distribución + chart pre/proceso/post por país.
12. **¿Es pre o post-compra? (pregunta-respuesta)**: repetición ampliada con conclusión explícita y 3 cifras destacadas.
13. **Distribución por fase — global y por país**: chart global de 7 categorías + chart país + validación cruzando con datos reales de compradores (JSON/tabla de pedidos) + chart de ratio pre:post por país.
14. **¿Qué preguntan en cada fase?**: 3 charts (top temas dentro de pre-compra, dentro de en-proceso, dentro de post-compra) + 3 insights.
15. **Hallazgos clave (fase)**: 6 tarjetas.

### Sección E — Fuentes de tráfico (slides 16-21)
16. **Fuentes de tráfico**: 4 tarjetas (Nissei.com / ComprasParaguai / Ref. portugués / sin referencia) + 3 cifras destacadas + nota de metodología (explicar literalmente cómo se detecta cada fuente por texto).
17. **ComprasParaguai — origen geográfico**: chart de país de origen + chart de origen de tráfico por país (todas las fuentes) + 3 insights.
18. **Abandono por fuente**: chart de abandono global por fuente + chart de abandono de ComprasParaguai por país + insight + hipótesis de por qué (3-4 razones).
19. **Productos por fuente**: 2 charts de top-10 marcas (CP vs. Nissei.com) + top-5 productos específicos por cada fuente (con conteo de menciones).
20. **Evolución mensual por fuente**: chart de evolución mes a mes + chart de peso relativo de cada fuente dentro de cada país.
21. **Hallazgos clave (fuentes)**: 6 tarjetas.

### Sección F — Consultas comerciales por país (slides 22-27)
22. **Overview por país**: 4 tarjetas de volumen + perfil cualitativo por país (transaccional / informacional / comparador / precio-sensitivo) con 2-3 cifras clave cada uno.
23. **Perfil agrupado por categoría**: 1 chart de barras agrupadas (categorías: precio, pago, envío, stock, producto, proceso de compra, post-venta, tienda, pide humano) × país.
24. **Detalle precio/pago/envío**: 3 charts de sub-categorías dentro de cada uno de esos 3 temas, por país.
25. **Top-15 temas — Paraguay y Brasil**: 2 charts de ranking completo de temas detectados.
26. **Top-15 temas — Argentina y Otros**: idem para los otros 2 países.
27. **Hallazgos por país**: resumen cualitativo de cada perfil + 2 hallazgos transversales (ej. necesidad de FAQ diferenciado por país).

### Sección G — Deep dive: Celulares (slides 28-31)
28. **Overview celulares**: volumen por país + top de consulta dominante por país + modelo #1 + 3 cifras destacadas + chart de top-modelos por país.
29. **Top-10 preguntas — Paraguay y Brasil**: 2 charts.
30. **Argentina + comparativa**: chart Argentina + chart comparativo "misma pregunta, distinto peso" (3 países) + 3 insights puntuales.
31. **Hallazgos celulares**: 6 tarjetas.

### Sección H — Deep dive: Pagos (slides 32-35)
32. **Overview pagos**: volumen + perfil por país.
33. **Top-10 — Paraguay y Brasil**: 2 charts.
34. **Argentina + moneda de pago**: chart Argentina + chart de preferencia de moneda.
35. **Hallazgos pagos**: tarjetas.

### Sección I — Deep dive: Envío/entrega (slides 36-39)
36. **Overview envío**: volumen + sub-temas detectados (19).
37. **Top-10 — Paraguay y Brasil**.
38. **Argentina + problemas de envío específicos**.
39. **Hallazgos envío**.

### Sección J — Análisis profundo pre-compra → conversión (slides 40-45)
40. **Portada de sección**: "quiero comprar" como intención explícita — volumen y definición.
41. **Origen del "quiero comprar"**: de qué fuente/canal llegan esas conversaciones.
42. **Flujo típico del comprador**: las 2 secuencias más comunes de mensajes/eventos.
43. **Intenciones pre-compra — Paraguay**: chart de multi-intención dentro de las conversaciones pre-compra.
44. **Tiempo chat→compra (Paraguay)**: histograma de días entre primer chat y primera compra.
45. **Conclusiones**: insight central (ej. "el bot no cierra la venta, el humano sí") + evidencia.

### Sección K — Cruce chats × pedidos reales (slides 46-48)
46. **Metodología del cruce**: cuántos compradores, cuántos chats, join por teléfono, tasa de match.
47. **Tiempo chat→compra vs. compra→consulta de estado**: 2 histogramas/charts.
48. **Hallazgos del cruce**: ej. "% que compra el mismo día que chatea".

### Sección L — Abandono y recurrencia (slides 49-54)
49. **Portada**: volumen de clientes nunca atendidos.
50. **Overview abandono y recurrencia**: preguntas guía de la sección.
51. **Tipo de cierre**: global y por país.
52. **¿Vuelven los no atendidos?**: tasa de retorno de clientes sin respuesta.
53. **Recurrencia y tiempo de retorno**: frecuencia de contacto y tiempo entre contactos.
54. **Hallazgos clave**.

### Sección M — Fricciones (slides 55-59)
55. **Portada**: 7 patrones de fricción, definición de cada uno.
56. **Fricción #1 (la más grave)**: agente ignora referencia de producto — volumen, % del total, ejemplo.
57. **Fricciones #2 y #3**: bot / espera sin feedback.
58. **Fricción #4 + menores**: loops de menú + otras.
59. **Top-3 fricciones + soluciones concretas**: mapeo problema→solución.

### Sección N — Reclamos de experiencia (slides 60-66)
60. **Overview reclamos CX**: volumen, top-10 por país (excluyendo problemas técnicos, que van aparte).
61. **Top-10 — Paraguay y Brasil**.
62. **Comparativa por categoría + alta severidad**.
63. **Hallazgos reclamos CX**.
64. **Problemas técnicos web/plataforma** (sección separada, volumen mucho menor).
65. **Ejemplos reales y quotes literales del cliente** + impacto en ventas.
66. **Hallazgos técnicos**.

### Sección O — Performance de operadores (slides 67-75)
67. **Portada**: 37 agentes, período.
68. **Tiempo de primera respuesta P50 por operador**: ranking top-15, color-coded por umbral.
69. **SLA — agentes de alto volumen (SAC masivo)**: línea de referencia = promedio global.
70. **% respondido en <15min vs. volumen diario**: scatter/cuadrante.
71. **Mensajes promedio por conversación** (por agente) — distinguir conversaciones VIP/complejas de baja eficiencia.
72. **Hallazgos operadores**.
73. **Evolución mensual SLA y abandono** (ene→feb→mar).
74. **SLA detallado bruto vs. hábil por país** (tabla completa).
75. **Gráficos adicionales**: funnel comercial Paraguay + SLA bruto vs hábil combinado.

### Sección P — Análisis adicionales y priorización temprana (slides 76-79)
76. **Compradores cruzados — chat vs. pedidos reales** (repetición ampliada de la sección K a nivel global).
77. **Intenciones por país + mapa de calor semanal**.
78. **Dimensionamiento por hora + matriz de priorización (preview)**: demanda vs. capacidad por hora + lista de 15 recomendaciones agrupadas en quick wins / estratégicos / graduales.
79. **Hallazgos — gráficos adicionales**.

### Sección Q — Solicitud de reseñas Google (slides 80-87)
80. **Portada + overview**: volumen, links usados, mes pico, dispersión entre agentes.
81. **Ranking por tasa de solicitud** (color-coded por umbral, 2 columnas top/bottom).
82. **Volumen absoluto + evolución mensual**.
83. **Hallazgos sobre reseñas** (dispersión, correlación volumen-tasa, conversión real).
84. **Reacción del cliente al pedido**: funnel de reacciones (silencio/agradeció/aceptó/confirmó/rechazó).
85. **Zoom en quienes SÍ respondieron**: quotes literales agrupados por tipo de reacción.
86. **Conclusiones sobre reseñas**: recomendación de cambiar el timing (automatizar post-entrega).
87. **Bot: % resuelto vs. escalado vs. directo-humano** + qué % es automatizable + roadmap de automatización en 3 fases.

### Sección R — 12 análisis adicionales enumerados (slides 88-101)
> Esta sección sigue el patrón explícito "Análisis N/12" — mantenerlo idéntico.

88. **Análisis 1/12 — Dimensionamiento por hora**: demanda vs. capacidad hora a hora + déficit máximo + hora pico + agentes máx. simultáneos.
89. **Análisis 2/12 — Atención en portugués a brasileños**: ranking de agentes por volumen de conversaciones BR + % de mensajes en portugués por agente.
90. **Análisis 3/12 — Productos con más reclamos**: tasa de reclamo por producto (reclamos/consultas).
91. **Análisis 4/12 — Customer effort**: mediana de mensajes para resolver, por agente.
92. **Hallazgos — análisis 1-4**.
93. **Análisis 5/12 — Menciones de competencia**: ranking de competidores mencionados en el texto de los chats (excluir explícitamente fuentes de tráfico como ComprasParaguai, que no son competencia).
94. **Análisis 6/12 — NPS**: distribución Excelente/Normal/Mala + score NPS + tasa de respuesta a la encuesta.
95. **Análisis 7/12 — Cross-sell**: conversaciones que mencionan 2+ categorías de producto + top pares de categorías mencionadas juntas.
96. **Análisis 8/12 — Estacionalidad**: conv/día promedio por día de semana + total mensual + top-10 días de mayor tráfico.
97. **Hallazgos — análisis 5-8**.
98. **Análisis 9/12 — Journey del cliente recurrente**: clientes con 2+ conversaciones + matriz de transición fase→fase (ej. PRE→PRE, PRE→PROCESO) + journey más común vs. journey "ideal".
99. **Análisis 10/12 — FCR (First Contact Resolution)**: % que no vuelve en 24h = resuelto en primer contacto, global + ranking top/bottom por agente.
100. **Análisis 11-12/12 — Templates vs. personalizado + Revenue perdido**: detección de mensajes repetidos/template por agente + modelo de estimación de revenue perdido total.
101. **Hallazgos — análisis 9-12**.

### Sección S — Síntesis final y cierre (slides 102-106)
102. **Resumen visual de 6 análisis complementarios**: NPS + competencia + cross-sell + FCR + productos problemáticos + estacionalidad + revenue perdido, todo en una sola slide de mosaico de mini-charts.
103. **Matriz de priorización — impacto vs. esfuerzo**: 15 recomendaciones agrupadas en 3 cuadrantes (quick wins / proyectos estratégicos / mejoras graduales) + horizonte de implementación (30/90/180 días).
104. **Top-3 problemas + Top-3 acciones de mayor ROI** (repetición de cierre, versión ejecutiva final, con el cálculo de impacto total consolidado).
105. **Hallazgos — dashboard Q1 2026** (síntesis de 6 hallazgos transversales de todo el trimestre).
106. **Conclusiones**: 9 bullets finales, cada uno con el hallazgo + su implicancia de negocio en una sola línea.

---

## 6. Checklist de validación antes de dar por terminada la generación

- [ ] Cada número que aparece en una slide de KPI también aparece (o es consistente con) el chart/tabla de su misma slide.
- [ ] Los 4 países aparecen siempre en el mismo orden: Paraguay, Brasil, Argentina, Otros.
- [ ] No hay ninguna slide de solo texto sin elemento visual.
- [ ] Cada sección temática (A-S) cierra con una slide de "Hallazgos".
- [ ] Los rangos de revenue perdido son consistentes entre sí en toda la presentación (mismo rango repetido, no cifras contradictorias).
- [ ] El análisis "12/12" está completo y numerado correctamente.
- [ ] El diseño (paleta, tipografía, ausencia de barras/líneas decorativas) es consistente slide a slide.
- [ ] `python scripts/office/validate.py` (skill de pptx) no reporta errores estructurales.

---

## 7. Nota final para quien use este prompt

Si el objetivo es **reproducir exactamente los mismos números**, lo crítico no es el copy/diseño (que podés ajustar a gusto) sino que la **lógica de clasificación de la sección 2** (detección de fuente por texto, taxonomía de intención, reglas de fase del journey, reglas de fricción) se implemente igual — esas reglas determinan los números, no el prompt en sí. Te recomiendo pedirle al modelo que primero escriba y te muestre el **código de clasificación** (las funciones de detección por keyword/regex) antes de generar las 106 slides, para poder auditar que la lógica tenga sentido con tus datos reales.
