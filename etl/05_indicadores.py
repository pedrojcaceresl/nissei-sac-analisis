"""
05_indicadores.py — traduce out/agregados/*.json (números ya calculados y
validados) a un JSON "listo para render": un objeto por slide, con el tipo de
gráfico sugerido y el estilo visual, siguiendo indicadores.md como único
índice de contenido (NO el prompt de 106 slides — ver decisión del usuario:
"solo las que tienen datos reales").

No inventa gráficos para datos que no existen: cada slide se arma leyendo un
campo puntual de un agregado ya generado. Si ese campo no está (porque el
agregado no se corrió o el dato no existe — ver out/agregados/00_limitaciones_
dataset.json), la slide se omite y queda listada en "omitidas" con el motivo,
en vez de rellenarse con algo inventado.

Uso: python 05_indicadores.py
Salida: out/presentacion/indicadores_slides.json
"""
import json
from pathlib import Path
from _util import requerir_archivo

ROOT = Path(__file__).resolve().parent.parent
AGREGADOS = ROOT / "out" / "agregados"
OUT = ROOT / "out" / "presentacion"
OUT.mkdir(parents=True, exist_ok=True)

# mismo tema que render_engine.js (sección 4 del prompt reconstruido) — única
# fuente de verdad de estilo, así el JSON ya sale con fondo oscuro y texto
# blanco/gris claro, nunca texto negro sobre fondo oscuro.
ESTILO = {
    "bg": "0B1B2E",
    "acento": "2DD9C4",
    "alerta": "FF6B4A",
    "texto": "FFFFFF",
    "textoSec": "B8C4D0",
}

_cache = {}


def leer(nombre):
    if nombre not in _cache:
        path = AGREGADOS / f"{nombre}.json"
        _cache[nombre] = json.loads(path.read_text()) if path.exists() else None
    return _cache[nombre]


def get(nombre, *keys):
    """Navega un agregado por keys anidadas; None si falta el archivo o la key."""
    d = leer(nombre)
    for k in keys:
        if d is None:
            return None
        d = d.get(k) if isinstance(d, dict) else None
    return d


omitidas = []
slides = []
_seq = [0]


def slide(seccion, titulo, tipo_slide, tipo_grafico, data, insight=None, fuente=None):
    """Registra una slide si `data` tiene contenido real; si no, la anota en
    omitidas con el motivo (para que quede trazable qué se dejó afuera)."""
    _seq[0] += 1
    sid = f"{_seq[0]:02d}"
    vacio = data is None or (isinstance(data, dict) and not any(v is not None for v in data.values()))
    if vacio:
        omitidas.append({"id": sid, "titulo": titulo, "motivo": "sin dato real disponible", "fuente": fuente})
        return
    slides.append({
        "id": sid,
        "seccion": seccion,
        "titulo": titulo,
        "tipo_slide": tipo_slide,          # portada | kpi_row | grafico | tabla
        "tiene_grafico": tipo_grafico is not None,
        "tipo_grafico": tipo_grafico,      # kpi | barra_horizontal | barra_vertical | linea | torta | tabla | None
        "data": data,
        "insight": insight,
        "fuente": fuente,
    })


def main():
    requerir_archivo(AGREGADOS / "01_resumen_ejecutivo.json", "Corré primero: python etl/04_aggregate.py")
    resumen = leer("01_resumen_ejecutivo")

    # ---------- 1. Resumen General ----------
    slide("Resumen General", "Nissei SAC — Junio 2026", "portada", None, {
        "conversaciones": get("01_resumen_ejecutivo", "conversaciones"),
        "clientes_unicos": get("01_resumen_ejecutivo", "clientes_unicos"),
        "total_agentes": get("01_resumen_ejecutivo", "total_agentes"),
        "total_mensajes": get("01_resumen_ejecutivo", "total_mensajes"),
    }, fuente="01_resumen_ejecutivo")

    slide("Resumen General", "Volumen general", "kpi_row", "kpi", {
        "Conversaciones": get("01_resumen_ejecutivo", "conversaciones"),
        "Clientes únicos": get("01_resumen_ejecutivo", "clientes_unicos"),
        "Agentes que atendieron": get("01_resumen_ejecutivo", "total_agentes"),
        "Mensajes totales": get("01_resumen_ejecutivo", "total_mensajes"),
    }, insight="clientes_unicos solo cuenta WhatsApp (ver 01_resumen_ejecutivo.clientes_unicos_metodologia)",
        fuente="01_resumen_ejecutivo")

    slide("Resumen General", "Conversaciones por canal", "grafico", "torta",
          get("01_resumen_ejecutivo", "distribucion_canal"), fuente="01_resumen_ejecutivo")

    # ---------- 2. Indicadores Operativos ----------
    slide("Indicadores Operativos", "SLA (tiempo de respuesta) bruto vs. hábil", "kpi_row", "kpi", {
        "SLA bruto p50 (min)": get("10_sla_bruto_vs_habil", "global", "bruto", "p50_min"),
        "SLA bruto p90 (min)": get("10_sla_bruto_vs_habil", "global", "bruto", "p90_min"),
        "SLA hábil p50 (min)": get("10_sla_bruto_vs_habil", "global", "habil", "p50_min"),
        "SLA hábil p90 (min)": get("10_sla_bruto_vs_habil", "global", "habil", "p90_min"),
    }, insight="hábil asume horario 8-22h todos los días, supuesto no confirmado con el negocio",
        fuente="10_sla_bruto_vs_habil")

    slide("Indicadores Operativos", "Tiempo promedio de resolución", "kpi_row", "kpi", {
        "p50 (min)": get("10_sla_bruto_vs_habil", "global", "tiempo_resolucion", "p50_min"),
        "p90 (min)": get("10_sla_bruto_vs_habil", "global", "tiempo_resolucion", "p90_min"),
    }, fuente="10_sla_bruto_vs_habil")

    total = get("01_resumen_ejecutivo", "conversaciones")
    sin_resp = get("01_resumen_ejecutivo", "sin_respuesta")
    slide("Indicadores Operativos", "Conversaciones atendidas vs. abandonadas", "kpi_row", "kpi", {
        "Conversaciones atendidas": (total - sin_resp) if total is not None and sin_resp is not None else None,
        "Conversaciones abandonadas": sin_resp,
        "% de abandono": get("01_resumen_ejecutivo", "abandono_pct"),
    }, insight=get("01_resumen_ejecutivo", "abandono_metodologia"), fuente="01_resumen_ejecutivo")

    slide("Indicadores Operativos", "FCR (resolución en primer contacto) y recontactos", "kpi_row", "kpi", {
        "FCR (%)": get("99_fcr", "fcr_global_pct"),
        "Recontacto en 24h (%)": get("99_fcr", "vuelve_en_24h_pct"),
    }, insight=get("99_fcr", "nota"), fuente="99_fcr")

    # ---------- 3. Distribución Temporal ----------
    slide("Distribución Temporal", "Conversaciones por día de semana", "grafico", "barra_vertical",
          get("96_estacionalidad", "por_dia_semana"), fuente="96_estacionalidad")

    slide("Distribución Temporal", "Top 10 días de mayor tráfico", "tabla", "tabla",
          get("96_estacionalidad", "top10_dias_mayor_trafico"), fuente="96_estacionalidad")

    slide("Distribución Temporal", "Conversaciones por hora", "grafico", "linea",
          get("05_distribucion_horaria", "conversaciones_por_hora"),
          insight=get("05_distribucion_horaria", "nota"), fuente="05_distribucion_horaria")

    slide("Distribución Temporal", "Dentro / fuera de horario laboral", "grafico", "torta", {
        "Dentro de horario": get("05_distribucion_horaria", "dentro_horario_pct"),
        "Fuera de horario": get("05_distribucion_horaria", "fuera_horario_pct"),
    }, fuente="05_distribucion_horaria")

    # ---------- 4. Distribución por Agente ----------
    slide("Distribución por Agente", "Conversaciones atendidas por agente (top 15)", "grafico", "barra_horizontal",
          dict(list(sorted((get("67_operadores", "volumen_por_agente") or {}).items(),
                            key=lambda kv: -kv[1]))[:15]),
          fuente="67_operadores")

    slide("Distribución por Agente", "SLA de primera respuesta por agente (min, top 15 más rápidos)",
          "grafico", "barra_horizontal",
          dict(list((get("67_operadores", "sla_p50_por_agente_min") or {}).items())[:15]),
          fuente="67_operadores")

    slide("Distribución por Agente", "Tiempo de resolución por agente (min, top 15 más rápidos)",
          "grafico", "barra_horizontal",
          dict(list(sorted((get("67_operadores", "tiempo_resolucion_p50_por_agente_min") or {}).items(),
                            key=lambda kv: kv[1]))[:15]),
          fuente="67_operadores")

    # ---------- 5. Distribución Geográfica ----------
    slide("Distribución Geográfica", "Conversaciones por país", "grafico", "barra_horizontal",
          get("01_resumen_ejecutivo", "por_pais"), fuente="01_resumen_ejecutivo")

    slide("Distribución Geográfica", "Clientes por país", "grafico", "barra_horizontal",
          get("02_clientes_abandono_por_pais", "clientes_unicos_por_pais"),
          fuente="02_clientes_abandono_por_pais")

    slide("Distribución Geográfica", "Abandono por país (%)", "grafico", "barra_horizontal",
          get("02_clientes_abandono_por_pais", "abandono_pct_por_pais"),
          fuente="02_clientes_abandono_por_pais")

    slide("Distribución Geográfica", "SLA bruto por país (p50, min)", "grafico", "barra_horizontal",
          {p: v["p50_min"] for p, v in (get("10_sla_bruto_vs_habil", "por_pais", "bruto") or {}).items() if v},
          fuente="10_sla_bruto_vs_habil")

    # ---------- 6. Clasificación de Conversaciones ----------
    slide("Clasificación de Conversaciones", "Fase del journey (Precompra / Proceso / Postventa / Mixtas)",
          "grafico", "torta", get("11_fase_journey", "global"), fuente="11_fase_journey")

    slide("Clasificación de Conversaciones", "Fase del journey por país (%)", "tabla", "tabla",
          get("11_fase_journey", "por_pais"), fuente="11_fase_journey")

    # ---------- 7. Motivos de Contacto ----------
    slide("Clasificación de Motivos de Contacto", "Principales motivos de contacto",
          "grafico", "barra_horizontal", get("03_motivos_contacto", "por_intencion"),
          insight=get("03_motivos_contacto", "nota"), fuente="03_motivos_contacto")

    slide("Clasificación de Motivos de Contacto", "Reclamos y cambios/devoluciones (postventa)",
          "grafico", "barra_horizontal", get("60_reclamos_cx", "global"), fuente="60_reclamos_cx")

    slide("Clasificación de Motivos de Contacto", "Consultas técnicas (problemas de plataforma)",
          "kpi_row", "kpi", {
              "Conversaciones": get("64_problemas_tecnicos", "conversaciones"),
              "% del total": get("64_problemas_tecnicos", "pct_del_total"),
          }, insight=get("64_problemas_tecnicos", "nota"), fuente="64_problemas_tecnicos")

    slide("Clasificación de Motivos de Contacto", "Sin motivo de contacto detectado", "kpi_row", "kpi", {
        "Conversaciones sin intención detectada": get("03_motivos_contacto", "sin_intencion_detectada"),
    }, insight="conversaciones que no matchearon ningún patrón de intención de taxonomias.yaml — no están en el gráfico de motivos porque no hay con qué clasificarlas, no porque se hayan descartado",
        fuente="03_motivos_contacto")

    omitidas.append({"titulo": "Conversaciones abiertas y cerradas",
                      "motivo": "conversation_state no tiene ningún valor de abierto/cerrado (0 matches sobre 138 estados distintos) — no es un dato que este CSV registre"})

    # ---------- 8. Productos ----------
    slide("Productos", "Productos más consultados (top 20)", "grafico", "barra_horizontal",
          get("08_productos_consultados", "top20_productos"),
          insight=get("08_productos_consultados", "nota"), fuente="08_productos_consultados")

    slide("Productos", "Conversión: con producto identificado vs. sin identificar", "kpi_row", "kpi", {
        "Conversaciones con producto identificado (%)": get("08_productos_consultados", "pct_del_total"),
        "Conversión con producto identificado (%)": get("08_productos_consultados", "conversion_con_producto_identificado_pct"),
        "Conversión sin producto identificado (%)": get("08_productos_consultados", "conversion_sin_producto_identificado_pct"),
    }, fuente="08_productos_consultados")

    slide("Productos", "Productos mencionados en lenguaje natural por el cliente (top 20)",
          "grafico", "barra_horizontal", get("08b_productos_lenguaje_natural", "top20_productos_mencionados"),
          insight=get("08b_productos_lenguaje_natural", "nota"), fuente="08b_productos_lenguaje_natural")

    slide("Productos", "Marcas más consultadas (top 15)", "grafico", "barra_horizontal",
          get("93b_marcas_cross_sell", "top_marcas"),
          insight=get("93b_marcas_cross_sell", "nota"), fuente="93b_marcas_cross_sell")

    slide("Productos", "Categorías de producto más consultadas", "grafico", "barra_horizontal",
          get("06_categorias_producto", "top_categorias"),
          insight=get("06_categorias_producto", "nota"), fuente="06_categorias_producto")

    slide("Productos", "Conversión por categoría de producto (%)", "grafico", "barra_horizontal",
          get("06_categorias_producto", "conversion_por_categoria_pct"), fuente="06_categorias_producto")

    slide("Productos", "Conversión por marca (%)", "grafico", "barra_horizontal",
          get("06_categorias_producto", "conversion_por_marca_pct"), fuente="06_categorias_producto")

    slide("Productos", "SKU (código de producto) mencionados en el chat (top 20)", "grafico", "barra_horizontal",
          get("07_sku", "top20_sku_mencionados"),
          insight=get("07_sku", "nota"), fuente="07_sku")

    slide("Productos", "Conversión: con SKU mencionado vs. sin SKU", "kpi_row", "kpi", {
        "Conversaciones con SKU (%)": get("07_sku", "pct_del_total"),
        "Conversión con SKU (%)": get("07_sku", "conversion_con_sku_pct"),
        "Conversión sin SKU (%)": get("07_sku", "conversion_sin_sku_pct"),
    }, insight="mencionar un SKU no correlaciona con más conversión — casi lo mismo con o sin, no es una señal fuerte de intención de compra por sí sola",
        fuente="07_sku")

    # ---------- 9. Indicadores Comerciales ----------
    slide("Indicadores Comerciales", "Conversaciones por categoría comercial", "grafico", "barra_horizontal",
          get("04_categoria_comercial", "por_categoria"),
          insight=get("04_categoria_comercial", "nota"), fuente="04_categoria_comercial")

    slide("Indicadores Comerciales", "Conversión: venta concretada vs. pedido generado por bot",
          "kpi_row", "kpi", {
              "Venta concretada (%)": get("101_conversion", "venta_concretada", "pct"),
              "Pedido generado por bot (%)": get("101_conversion", "pedido_generado_bot", "pct"),
              "Conversión ampliada (%)": get("101_conversion", "conversion_ampliada_venta_o_pedido_bot", "pct"),
              "Sin venta / sin interés (%)": get("101_conversion", "sin_venta", "pct"),
          }, insight=get("101_conversion", "advertencia_piso_no_techo"), fuente="101_conversion")

    slide("Indicadores Comerciales", "Venta concretada por país (%)", "grafico", "barra_horizontal",
          get("101_conversion", "venta_concretada_por_pais"), fuente="101_conversion")

    slide("Indicadores Comerciales", "Venta concretada por fase del journey (%)", "grafico", "barra_horizontal",
          get("101_conversion", "venta_concretada_por_fase"), fuente="101_conversion")

    slide("Indicadores Comerciales", "Conversaciones potencialmente perdidas", "kpi_row", "kpi", {
        "Sin venta / sin interés": get("101_conversion", "sin_venta", "conversaciones"),
        "Sin respuesta (abandono)": get("01_resumen_ejecutivo", "sin_respuesta"),
    }, fuente="101_conversion + 01_resumen_ejecutivo")

    slide("Indicadores Comerciales", "Segmento B2B (Nissei Empresas) vs. retail", "kpi_row", "kpi", {
        "Conversaciones B2B": get("11_segmento_b2b", "conversaciones_b2b"),
        "% del total": get("11_segmento_b2b", "pct_del_total"),
        "Venta concretada B2B (%)": get("11_segmento_b2b", "venta_concretada_b2b_pct"),
        "Venta concretada retail (%)": get("11_segmento_b2b", "venta_concretada_retail_pct"),
    }, insight=get("11_segmento_b2b", "nota"), fuente="11_segmento_b2b")

    slide("Indicadores Comerciales", "Agentes del equipo B2B (top 10)", "grafico", "barra_horizontal",
          get("11_segmento_b2b", "agentes_b2b"), fuente="11_segmento_b2b")

    # ---------- 10b. Extra operativo: envío/retiro y derivación interna ----------
    slide("Indicadores Operativos", "Tipo de envío / retiro preferido", "grafico", "torta",
          get("09_tipo_envio", "distribucion"),
          insight=get("09_tipo_envio", "nota"), fuente="09_tipo_envio")

    slide("Indicadores Operativos", "Derivación interna por área", "grafico", "barra_horizontal",
          get("10_destino_derivacion", "distribucion"),
          insight=get("10_destino_derivacion", "nota"), fuente="10_destino_derivacion")

    # ---------- 10. Fuentes de tráfico (insumo para insights Q1-style) ----------
    slide("Información para Insights", "Fuentes de tráfico", "grafico", "barra_horizontal",
          get("16_fuentes_trafico", "por_fuente"), fuente="16_fuentes_trafico")

    slide("Información para Insights", "Abandono por fuente de tráfico (%)", "grafico", "barra_horizontal",
          get("16_fuentes_trafico", "abandono_por_fuente_pct"), fuente="16_fuentes_trafico")

    slide("Información para Insights", "Automatización: bot resuelve vs. escala a humano",
          "grafico", "torta", {
              "Resuelto sin escalar (%)": get("87_bot_vs_humano", "resuelto_sin_escalar_pct"),
              "Escalado a humano (%)": get("87_bot_vs_humano", "escalado_a_humano_pct"),
          }, fuente="87_bot_vs_humano")

    slide("Información para Insights", "Fricciones detectadas", "kpi_row", "kpi", {
        "Loop de menú (bot)": get("55_fricciones", "loop_menu", "conversaciones"),
        "Ignora referencia de producto": get("55_fricciones", "ignora_producto", "conversaciones"),
        "Nunca escaló a humano": get("55_fricciones", "sin_escalar_a_humano", "conversaciones"),
    }, insight=get("55_fricciones", "nota"), fuente="55_fricciones")

    # ---------- 11. Proxy de pedidos (sin tabla de pedidos real, ver 102_proxy_pedidos.nota) ----------
    slide("Indicadores Comerciales", "Tiempo entre primer mensaje y confirmación de pedido", "kpi_row", "kpi", {
        "p50 (horas)": get("102_proxy_pedidos", "tiempo_primera_conversacion_a_pedido", "p50_horas"),
        "p90 (horas)": get("102_proxy_pedidos", "tiempo_primera_conversacion_a_pedido", "p90_horas"),
        "Conversaciones medidas": get("102_proxy_pedidos", "tiempo_primera_conversacion_a_pedido", "conversaciones_medidas"),
    }, insight=get("102_proxy_pedidos", "tiempo_primera_conversacion_a_pedido", "nota"), fuente="102_proxy_pedidos")

    slide("Indicadores Comerciales", "Match por teléfono: consulta → compra en otra conversación", "kpi_row", "kpi", {
        "Clientes con conversión posterior": get("102_proxy_pedidos", "match_telefono_pre_compra_a_venta", "clientes_con_conversion_posterior"),
        "Tiempo promedio (horas)": get("102_proxy_pedidos", "match_telefono_pre_compra_a_venta", "tiempo_promedio_horas"),
    }, insight=get("102_proxy_pedidos", "match_telefono_pre_compra_a_venta", "nota"), fuente="102_proxy_pedidos")

    slide("Indicadores Comerciales", "Ticket promedio y revenue potencial perdido (proxy)", "kpi_row", "kpi", {
        "Ticket promedio detectado (Gs.)": get("102_proxy_pedidos", "ticket_promedio_detectado", "monto_gs"),
        "Conversaciones con monto detectado": get("102_proxy_pedidos", "ticket_promedio_detectado", "conversaciones_con_monto_detectado"),
        "Revenue potencial perdido (Gs.)": get("102_proxy_pedidos", "revenue_potencial_perdido_proxy", "monto_gs"),
    }, insight=get("102_proxy_pedidos", "revenue_potencial_perdido_proxy", "nota"), fuente="102_proxy_pedidos")

    # productos que finalizaron en compra vs. no: cubierto arriba por
    # "Conversión por categoría de producto" y "Conversión por marca" (slides
    # de Productos) — es el mismo indicador visto desde el lado de producto.

    payload = {
        "estilo": ESTILO,
        "generado_de": "out/agregados/*.json (chats-updated.xlsx, junio 2026)",
        "slides": slides,
        "omitidas": omitidas,
    }
    out_path = OUT / "indicadores_slides.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    print(f"{len(slides)} slides con datos reales, {len(omitidas)} omitidas por falta de dato.")
    print(f"-> {out_path}")


if __name__ == "__main__":
    main()
