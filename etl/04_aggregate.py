"""
04_aggregate.py — el único output de todo el ETL que se sube al chat.
Lee data/03_clasificadas.parquet (ya limpio y clasificado) y escribe un JSON
chico por sección, siguiendo el índice de prompt_reconstruido_nissei_sac.md.
Uso: python 04_aggregate.py
Salida: out/agregados/seccion_XX.json (uno por sección)
"""
import importlib.util
import json
import math
from pathlib import Path
import pandas as pd
from _util import requerir_archivo

# 03_classify.py no se puede "import" normal (el nombre arranca con dígito) —
# se carga por ruta para reusar modelo_base()/construir_vocabulario_y_regex()
# tal cual, sin duplicar la lógica de normalización acá.
_spec = importlib.util.spec_from_file_location("clasificador", Path(__file__).parent / "03_classify.py")
clasificador = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clasificador)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "out" / "agregados"
OUT.mkdir(parents=True, exist_ok=True)


def _sanear_nan(obj):
    """NaN es válido para json.dumps de Python pero NO es JSON estándar (Node
    no lo puede parsear) — aparece cuando un groupby de un país/fase sin datos
    da 0/0. Se convierte a None (-> null) recursivamente antes de escribir."""
    if isinstance(obj, float) and math.isnan(obj):
        return None
    if isinstance(obj, dict):
        return {k: _sanear_nan(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanear_nan(v) for v in obj]
    return obj


def guardar(nombre, data):
    path = OUT / f"{nombre}.json"
    path.write_text(json.dumps(_sanear_nan(data), ensure_ascii=False, indent=2, default=str))
    print(f"  {nombre}.json  ({path.stat().st_size} bytes)")


ORDEN_PAISES = ["Paraguay", "Brasil", "Argentina", "España", "Bolivia", "Uruguay",
                 "Otros", "Sin dato (canal sin teléfono)"]


def reordenar(d: dict, orden=ORDEN_PAISES) -> dict:
    return {k: d[k] for k in orden if k in d} | {k: v for k, v in d.items() if k not in orden}


def main():
    requerir_archivo(DATA / "03_clasificadas.parquet", "Corré primero: python etl/03_classify.py")
    conv = pd.read_parquet(DATA / "03_clasificadas.parquet")
    # NOTA metodológica: `time_first_answer` nunca viene nulo en este export (siempre
    # hay un valor, incluso 0), así que no sirve como proxy de abandono. Usamos en su
    # lugar el estado que el propio sistema le puso a la conversación cuando contiene
    # "Sin Respuesta" (ej. "Stock y Precio (Sin Respuesta)") — es un piso, no el número
    # exacto de abandono real, porque depende de que el agente haya tipificado así.
    sin_resp = conv["estado"].astype(str).str.contains("sin respuesta", case=False, na=False)

    guardar("01_resumen_ejecutivo", {
        "conversaciones": len(conv),
        "clientes_unicos": int(conv["telefono"].nunique()),
        "clientes_unicos_metodologia": (
            "Corregido: fuente ahora es chats-updated.xlsx (teléfono como int64 "
            "exacto en origen, sin la notación científica que truncaba chats-junio.csv). "
            "clientes_unicos, FCR, recurrencia y journey recurrente ya usan el teléfono "
            "completo, y SOLO cuentan WhatsApp — en instagram/facebook, id_channel es "
            "un ID de cuenta interno (no un teléfono real, ver "
            "out/exploracion/00b_hallazgos.md sección 3b), así que 'telefono' queda "
            "vacío para esas conversaciones y no se mezclan con clientes de WhatsApp."
        ),
        "abandono_pct": round(100 * sin_resp.mean(), 1),
        "sin_respuesta": int(sin_resp.sum()),
        "abandono_metodologia": (
            "proxy = estado del sistema contiene 'Sin Respuesta'; time_first_answer "
            "nunca es nulo en este export y no sirve como proxy directo"
        ),
        "sla_p50_bruto_min": round(conv["time_first_answer"].median() / 60, 1),
        "nps_promedio": round(conv["nps"].mean(), 1) if conv["nps"].notna().any() else None,
        "por_pais": reordenar(conv["pais"].value_counts().to_dict()),
        "total_mensajes": int(conv["n_msgs"].sum()),
        "total_agentes": int(conv.loc[conv["escalo_a_humano"], "agente"].nunique()),
        "distribucion_canal": conv["msg_channel"].value_counts().to_dict(),
    })

    # --- Resumen general (cont.) — clientes/abandono por país, motivos de contacto,
    #     categoría comercial, distribución horaria ---------------------------------
    guardar("02_clientes_abandono_por_pais", {
        "clientes_unicos_por_pais": (
            conv.dropna(subset=["telefono"]).groupby("pais")["telefono"].nunique()
            .reindex(ORDEN_PAISES).dropna().astype(int).to_dict()
        ),
        "abandono_pct_por_pais": (
            conv.assign(sin_resp=sin_resp).groupby("pais")["sin_resp"].mean()
            .mul(100).round(1).reindex(ORDEN_PAISES).dropna().to_dict()
        ),
    })

    guardar("03_motivos_contacto", {
        "nota": "conteo de conversaciones por intención detectada (una conversación puede tener varias intenciones); 'sin_intencion_detectada' son las que no matchearon ningún patrón de taxonomias.yaml",
        "por_intencion": conv["intenciones"].explode().value_counts().to_dict(),
        "sin_intencion_detectada": int((conv["intenciones"].map(len) == 0).sum()),
    })

    guardar("04_categoria_comercial", {
        "nota": (
            "conversation_category tal cual la tipifica el sistema. OJO: 'postventa' "
            "tiene DOS señales distintas en este proyecto que NO son intercambiables — "
            "'Atención / Postventa' acá es una categoría del sistema con solo 9 casos "
            "(el agente casi nunca la usa), mientras que fase='post_compra' (ver "
            "11_fase_journey.json) es la taxonomía propia por texto y da 42% del total. "
            "Para 'conversaciones relacionadas con postventa' usar fase, no esta categoría."
        ),
        "por_categoria": conv["categoria"].value_counts().to_dict(),
    })

    conv["hora"] = conv["fecha"].dt.hour
    dentro_horario = conv["hora"].between(8, 21)  # mismo supuesto 8-22h que segundos_habiles en 03_classify.py
    guardar("05_distribucion_horaria", {
        "nota": "usa el mismo supuesto de horario hábil (8-22h, sin ajustar por huso horario por país) que 03_classify.py — no confirmado con el negocio",
        "conversaciones_por_hora": conv["hora"].value_counts().sort_index().to_dict(),
        "dentro_horario_pct": round(100 * dentro_horario.mean(), 1),
        "fuera_horario_pct": round(100 * (~dentro_horario).mean(), 1),
    })

    guardar("11_fase_journey", {
        "global": conv["fase"].value_counts().to_dict(),
        "por_pais": (
            conv.groupby("pais")["fase"].value_counts(normalize=True)
            .mul(100).round(1).unstack().to_dict()
        ),
    })

    guardar("16_fuentes_trafico", {
        "por_fuente": conv["fuente"].value_counts().to_dict(),
        "abandono_por_fuente_pct": (
            conv.assign(sin_resp=sin_resp)
            .groupby("fuente")["sin_resp"].mean().mul(100).round(1).to_dict()
        ),
    })

    # ThinkChat / ThinkChat Soporte son cuentas de bot, no agentes humanos —
    # se excluyen de estos rankings para no mezclar volumen de bot (16.201,
    # ~7x el agente humano de mayor volumen) con desempeño de personas.
    BOTS = {"ThinkChat", "ThinkChat Soporte"}
    conv_humanos = conv[~conv["agente"].isin(BOTS)]
    guardar("67_operadores", {
        "nota": "excluye ThinkChat/ThinkChat Soporte (cuentas de bot, no agentes humanos)",
        "sla_p50_por_agente_min": (
            conv_humanos.groupby("agente")["time_first_answer"].median().div(60).round(1)
            .sort_values().to_dict()
        ),
        "tiempo_resolucion_p50_por_agente_min": (
            conv_humanos.groupby("agente")["time_total"].median().div(60).round(1)
            .sort_values().to_dict()
        ),
        "volumen_por_agente": conv_humanos["agente"].value_counts().to_dict(),
        "volumen_bot": conv.loc[conv["agente"].isin(BOTS), "agente"].value_counts().to_dict(),
    })

    guardar("93_competencia", {
        "menciones": (
            conv["menciona_competencia"].explode().value_counts().to_dict()
        ),
    })

    # --- Sección C — SLA bruto vs. hábil (slide 10) ---------------------------
    def p50_p90(s):
        s = s.dropna()
        return {"p50_min": round(s.median() / 60, 1), "p90_min": round(s.quantile(0.9) / 60, 1)} if len(s) else None

    guardar("10_sla_bruto_vs_habil", {
        "nota": (
            "SLA = Service Level Agreement — acá mide el tiempo hasta la primera "
            "respuesta al cliente, en minutos. 'hábil' asume horario 8-22h todos los "
            "días (supuesto, no confirmado con el negocio) y solo aplica a "
            "conversaciones escaladas a un agente humano; 'bruto' es sin ese filtro."
        ),
        "global": {
            "bruto": p50_p90(conv["time_first_answer"]),
            "habil": p50_p90(conv["sla_habil_seg"]),
            "tiempo_resolucion": p50_p90(conv["time_total"]),
        },
        "por_pais": {
            "bruto": {p: p50_p90(g["time_first_answer"]) for p, g in conv.groupby("pais")},
            "habil": {p: p50_p90(g["sla_habil_seg"]) for p, g in conv.groupby("pais")},
        },
        "pct_bajo_15min_bruto": round(100 * (conv["time_first_answer"] < 900).mean(), 1),
    })

    # --- Sección M — Fricciones (slides 55-59) ---------------------------------
    n = len(conv)
    guardar("55_fricciones", {
        "nota": (
            "loop_menu: >=10 mensajes automáticos antes de un agente humano (la "
            "mediana normal del flujo de bot es 5, por eso NO se usa el umbral "
            "original de 3+ propuesto en taxonomias.yaml, que marcaba el 86% de "
            "los casos y no discrimina nada). ignora_producto: heurística de texto "
            "(SKU en el primer mensaje + primera respuesta humana corta que no lo "
            "menciona), no una detección semántica real."
        ),
        "loop_menu": {
            "conversaciones": int(conv["friccion_loop_menu"].sum()),
            "pct": round(100 * conv["friccion_loop_menu"].mean(), 1),
        },
        "ignora_producto": {
            "conversaciones": int(conv["friccion_ignora_producto"].sum()),
            "pct_sobre_con_sku": round(
                100 * conv["friccion_ignora_producto"].sum() / max(conv["primer_sku_cliente"].notna().sum(), 1), 1
            ),
        },
        "sin_escalar_a_humano": {
            "conversaciones": int((~conv["escalo_a_humano"]).sum()),
            "pct": round(100 * (~conv["escalo_a_humano"]).mean(), 1),
        },
    })

    # --- Sección N — Reclamos de experiencia (slides 60-66) --------------------
    reclamos_exp = conv.assign(reclamos_cx=conv["reclamos_cx"])
    guardar("60_reclamos_cx", {
        "global": reclamos_exp["reclamos_cx"].explode().value_counts().to_dict(),
        "por_pais": (
            reclamos_exp.explode("reclamos_cx")
            .dropna(subset=["reclamos_cx"])
            .groupby("pais")["reclamos_cx"].value_counts().unstack(fill_value=0)
            .reindex(ORDEN_PAISES).to_dict(orient="index")
        ),
    })
    guardar("64_problemas_tecnicos", {
        "conversaciones": int(conv["problema_tecnico"].sum()),
        "pct_del_total": round(100 * conv["problema_tecnico"].mean(), 1),
        "nota": "volumen bajo — reportado aparte de reclamos_cx porque la causa es de plataforma, no de producto",
    })

    # --- Sección Q — Solicitud de reseñas Google (slides 80-87) ----------------
    resenas = conv[conv["solicito_resena"]]
    guardar("80_resenas_google", {
        "conversaciones_con_pedido": int(len(resenas)),
        "pct_del_total": round(100 * len(resenas) / n, 1),
        "ranking_agentes_top15": (
            conv.groupby("agente")["solicito_resena"].mean().mul(100).round(1)
            .sort_values(ascending=False).head(15).to_dict()
        ),
        "funnel_reaccion": conv["reaccion_resena"].value_counts().to_dict(),
    })

    # --- Sección Q (cont.) — Bot resuelve vs. escala a humano (slide 87) -------
    guardar("87_bot_vs_humano", {
        "resuelto_sin_escalar_pct": round(100 * (~conv["escalo_a_humano"]).mean(), 1),
        "escalado_a_humano_pct": round(100 * conv["escalo_a_humano"].mean(), 1),
    })

    # --- Análisis 5-8/12 --------------------------------------------------------
    guardar("93b_marcas_cross_sell", {
        "top_marcas": conv["marcas"].explode().value_counts().head(15).to_dict(),
        "conversaciones_2plus_marcas_pct": round(
            100 * (conv["marcas"].map(len) >= 2).mean(), 1
        ),
        "nota": "cross-sell aproximado por co-mención de marcas en el mismo texto, no hay catálogo de categorías de producto en este CSV",
    })

    # --- Productos: categoría (por keyword) + SKU (Ref: NNNN detectado en texto) ---
    guardar("06_categorias_producto", {
        "nota": "categoría aproximada por palabra clave sobre texto_cliente (config/taxonomias.yaml:categoria_producto) — no hay catálogo real producto->categoría en este CSV",
        "top_categorias": conv["categorias_producto"].explode().value_counts().to_dict(),
        "conversion_por_categoria_pct": (
            conv.explode("categorias_producto").dropna(subset=["categorias_producto"])
            .groupby("categorias_producto")["venta_concretada"].mean().mul(100).round(2)
            .sort_values(ascending=False).to_dict()
        ),
        "conversion_por_marca_pct": (
            conv.explode("marcas").dropna(subset=["marcas"])
            .groupby("marcas")["venta_concretada"].mean().mul(100).round(2)
            .sort_values(ascending=False).to_dict()
        ),
    })

    con_producto = conv["producto_consultado"].notna()
    guardar("08_productos_consultados", {
        "nota": (
            "producto REAL extraído del texto del agente: plantilla de stock del bot "
            "('Aquí te detallo el stock...'/'Estoque disponível:') o cotización inline "
            "('código- PRODUCTO- precio gs', fallback cuando la plantilla no matchea) — "
            "es el catálogo interno de Nissei hablando, no una aproximación por palabra "
            "clave como categoria_producto. Válido solo para conversaciones donde el "
            "agente llegó a identificar/cotizar un producto puntual."
        ),
        "conversaciones_con_producto_identificado": int(con_producto.sum()),
        "pct_del_total": round(100 * con_producto.mean(), 1),
        "top20_productos": conv.loc[con_producto, "producto_consultado"].value_counts().head(20).to_dict(),
        "conversion_con_producto_identificado_pct": round(100 * conv.loc[con_producto, "venta_concretada"].mean(), 2),
        "conversion_sin_producto_identificado_pct": round(100 * conv.loc[~con_producto, "venta_concretada"].mean(), 2),
    })

    con_mencion_natural = conv["productos_mencionados_cliente"].map(len) > 0
    guardar("08b_productos_lenguaje_natural", {
        "nota": (
            "modelos detectados dentro del texto LIBRE del cliente (ej. 'tienen stock "
            "de iphone 17 pro max?'), buscando el vocabulario real de productos que "
            "Nissei ya cotizó en este mismo dataset (ver 03_classify.py:"
            "construir_vocabulario_y_regex — vocabulario derivado del propio catálogo, "
            "no inventado). Complementa 08_productos_consultados: ahí el AGENTE nombra "
            "el producto; acá es el CLIENTE quien lo menciona, incluso sin llegar nunca "
            "a la plantilla de stock."
        ),
        "conversaciones_con_mencion_natural": int(con_mencion_natural.sum()),
        "pct_del_total": round(100 * con_mencion_natural.mean(), 1),
        "top20_productos_mencionados": (
            conv.loc[con_mencion_natural, "productos_mencionados_cliente"]
            .explode().value_counts().head(20).to_dict()
        ),
        "conversion_con_mencion_natural_pct": round(100 * conv.loc[con_mencion_natural, "venta_concretada"].mean(), 2),
        "conversion_sin_mencion_natural_pct": round(100 * conv.loc[~con_mencion_natural, "venta_concretada"].mean(), 2),
    })

    # catálogo completo del vocabulario de productos (no solo el top 20) —
    # mismo vocabulario que usa 03_classify.py para detectar menciones en
    # lenguaje natural, acá queda persistido entero para poder revisarlo.
    vocabulario, _ = clasificador.construir_vocabulario_y_regex(conv)
    veces_agente = conv["producto_consultado"].map(clasificador.modelo_base).value_counts()
    veces_cliente = conv["productos_mencionados_cliente"].explode().value_counts()
    catalogo = {
        modelo: {
            "veces_nombrado_por_agente": int(veces_agente.get(modelo, 0)),
            "veces_mencionado_por_cliente": int(veces_cliente.get(modelo, 0)),
        }
        for modelo in vocabulario
    }
    catalogo_ordenado = dict(
        sorted(catalogo.items(),
               key=lambda kv: kv[1]["veces_nombrado_por_agente"] + kv[1]["veces_mencionado_por_cliente"],
               reverse=True)
    )
    guardar("08c_vocabulario_productos", {
        "nota": (
            f"catálogo COMPLETO de {len(vocabulario)} modelos — el mismo vocabulario que "
            "usa 03_classify.py para detectar menciones en lenguaje natural del cliente "
            "(construir_vocabulario_y_regex). Se construye a partir de nombres de "
            "producto que Nissei ya cotizó en este dataset (mínimo 3 menciones para "
            "entrar al vocabulario), no es un catálogo externo ni inventado."
        ),
        "total_modelos": len(vocabulario),
        "modelos": catalogo_ordenado,
    })

    guardar("11_segmento_b2b", {
        "nota": "canal B2B/corporativo, detectado por el saludo 'Bienvenido a Nissei Empresas' del agente — equipo dedicado, aparte de retail",
        "conversaciones_b2b": int(conv["es_b2b"].sum()),
        "pct_del_total": round(100 * conv["es_b2b"].mean(), 2),
        "agentes_b2b": conv.loc[conv["es_b2b"], "agente"].value_counts().head(10).to_dict(),
        "venta_concretada_b2b_pct": round(100 * conv.loc[conv["es_b2b"], "venta_concretada"].mean(), 2),
        "venta_concretada_retail_pct": round(100 * conv.loc[~conv["es_b2b"], "venta_concretada"].mean(), 2),
    })

    con_sku = conv["primer_sku_cliente"].notna()
    guardar("07_sku", {
        "nota": "SKU = Stock Keeping Unit, el código interno con el que un negocio identifica cada producto. Acá se detecta por patrón 'Ref: NNNN' en el primer mensaje del cliente (no es un catálogo, es lo que el cliente pegó del sitio) — ver primer_sku en 02_transform.py",
        "conversaciones_con_sku": int(con_sku.sum()),
        "pct_del_total": round(100 * con_sku.mean(), 1),
        "top20_sku_mencionados": conv.loc[con_sku, "primer_sku_cliente"].value_counts().head(20).to_dict(),
        "conversion_con_sku_pct": round(100 * conv.loc[con_sku, "venta_concretada"].mean(), 2),
        "conversion_sin_sku_pct": round(100 * conv.loc[~con_sku, "venta_concretada"].mean(), 2),
    })

    con_envio = conv["tipo_envio"].notna()
    guardar("09_tipo_envio", {
        "nota": "extraído del texto real del bot ('Tipo de envío: ...' en la plantilla de confirmación de pedido) — solo están las conversaciones donde se llegó a esa plantilla, no todas",
        "conversaciones_con_dato": int(con_envio.sum()),
        "pct_del_total": round(100 * con_envio.mean(), 1),
        "distribucion": conv.loc[con_envio, "tipo_envio"].value_counts().to_dict(),
    })

    con_cola = conv["destino_derivacion"].notna()
    guardar("10_destino_derivacion", {
        "nota": "área interna a la que deriva el agente, extraído de 'Destino Cola: ...' en el texto del sistema — solo conversaciones derivadas explícitamente con ese formato",
        "conversaciones_con_dato": int(con_cola.sum()),
        "pct_del_total": round(100 * con_cola.mean(), 1),
        "distribucion": conv.loc[con_cola, "destino_derivacion"].value_counts().to_dict(),
    })

    guardar("94_nps", {
        "tasa_respuesta_encuesta_pct": round(100 * conv["nps"].notna().mean(), 1),
        "distribucion": conv["nps"].dropna().value_counts().sort_index().to_dict(),
        "promedio": round(conv["nps"].mean(), 2) if conv["nps"].notna().any() else None,
    })

    DIAS_ES = {"Monday": "Lunes", "Tuesday": "Martes", "Wednesday": "Miércoles",
               "Thursday": "Jueves", "Friday": "Viernes", "Saturday": "Sábado", "Sunday": "Domingo"}
    ORDEN_DIAS = list(DIAS_ES.values())
    conv["fecha_dia"] = conv["fecha"].dt.date
    conv["dia_semana"] = conv["fecha"].dt.day_name().map(DIAS_ES)
    guardar("96_estacionalidad", {
        "por_dia_semana": (
            conv["dia_semana"].value_counts().reindex(ORDEN_DIAS).dropna().astype(int).to_dict()
        ),
        "top10_dias_mayor_trafico": (
            {str(k): v for k, v in conv["fecha_dia"].value_counts().head(10).items()}
        ),
    })

    # --- Análisis 9-10/12 --------------------------------------------------------
    conv_sorted = conv.sort_values("fecha")
    n_conv_por_cliente = conv_sorted.groupby("telefono").size()
    guardar("98_journey_recurrente", {
        "advertencia": "solo cubre WhatsApp (telefono real) — instagram/facebook no tienen teléfono en id_channel y quedan fuera de este agrupado, ver 01_resumen_ejecutivo.clientes_unicos_metodologia",
        "clientes_2plus_conversaciones": int((n_conv_por_cliente >= 2).sum()),
        "pct_clientes_recurrentes": round(100 * (n_conv_por_cliente >= 2).mean(), 1),
        "matriz_transicion_fase": (
            conv_sorted.groupby("telefono")["fase"]
            .apply(lambda s: list(zip(s, s.shift(-1))) if len(s) > 1 else [])
            .explode().dropna()
            .map(lambda t: f"{t[0]}->{t[1]}" if isinstance(t, tuple) and t[1] is not None else None)
            .dropna().value_counts().head(15).to_dict()
        ),
    })

    proxima_conv = conv_sorted.groupby("telefono")["fecha"].shift(-1)
    vuelve_24h = (proxima_conv - conv_sorted["fecha"]) <= pd.Timedelta(hours=24)
    guardar("99_fcr", {
        "nota": "FCR = First Contact Resolution (resolución en el primer contacto). Proxy usado acá: el cliente no vuelve a chatear en 24h desde la última actividad de la conversación. Agrupa por 'telefono' real (WhatsApp) — instagram/facebook no tienen teléfono y quedan fuera de este cálculo (ver 01_resumen_ejecutivo)",
        "fcr_global_pct": round(100 * (~vuelve_24h.fillna(False)).mean(), 1),
        "vuelve_en_24h_pct": round(100 * vuelve_24h.fillna(False).mean(), 1),
    })

    # --- Análisis 11/12 — templates vs. personalizado ---------------------------
    # Antes esto era un proxy por texto exactamente repetido (no sabíamos si un
    # mensaje era plantilla). Ahora se usa la columna real `template` del CSV,
    # agregada a nivel conversación en 02_transform.py (pct_msgs_template =
    # % de mensajes del agente marcados como plantilla por el propio sistema).
    con_template = conv["pct_msgs_template"].dropna()
    guardar("100_templates_vs_personalizado", {
        "nota": "% de mensajes de agente marcados como plantilla (columna `template` real del CSV, no un proxy de texto repetido)",
        "pct_global_msgs_template": round(100 * con_template.mean(), 1) if len(con_template) else None,
        "pct_conversaciones_solo_template": round(100 * (con_template == 1).mean(), 1) if len(con_template) else None,
        "top15_agentes_mas_template": (
            conv.groupby("agente")["pct_msgs_template"].mean().mul(100).round(1)
            .sort_values(ascending=False).head(15).to_dict()
        ),
    })

    # --- Conversión: venta_concretada / sin_venta según conversation_state -----
    # Definición basada en la clasificación real del sistema (no inferida por
    # texto) — ver out/exploracion/00b_hallazgos.md sección 0 y
    # 03_classify.py::es_venta_concretada/es_sin_venta.
    guardar("101_conversion", {
        "nota": (
            "venta_concretada/sin_venta vienen de conversation_state, tipificado por "
            "el propio agente — no son un proxy de texto. Se probó un proxy por regex "
            "(número de pedido / datos de transferencia en el texto) y se descartó: "
            "solo coincidía con el 33% de las conversaciones marcadas como venta "
            "concretada por el sistema."
        ),
        "advertencia_piso_no_techo": (
            "conversation_state es texto libre tipeado por el agente (138 valores "
            "distintos en junio, con variantes de mayúscula/espacio del mismo estado), "
            "y mezcla dos taxonomías: TEMA de la consulta ('WEB Stock y Precio', "
            "'Autofinalizado por BOT', etc. — ~70% del total) y RESULTADO ('Venta "
            "concretada', 'Sin venta / Sin interés'). El agente solo marca el estado "
            "de resultado si se toma el trabajo de actualizarlo; una venta real puede "
            "quedar tipificada con el estado de tema con el que arrancó el chat. Por "
            "eso venta_concretada_pct es un PISO (subestima la conversión real), no el "
            "número exacto — requeriría cruzar con pedidos reales para saberlo."
        ),
        "venta_concretada": {
            "conversaciones": int(conv["venta_concretada"].sum()),
            "pct": round(100 * conv["venta_concretada"].mean(), 2),
        },
        "pedido_generado_bot": {
            "conversaciones": int(conv["pedido_generado_bot"].sum()),
            "pct": round(100 * conv["pedido_generado_bot"].mean(), 2),
            "nota": (
                "estado='Pagos uso Exclusivo ECOMMERCE' — flujo 100% bot: el pedido se "
                "crea y se envía seguimiento de pago por WhatsApp ('Hemos recibido tu "
                "pedido N.º...' + datos de transferencia) SIN que un agente lo retipifique "
                "como Venta concretada después (651/1.113 nunca escalan a un humano). Es "
                "un pedido generado, no necesariamente pagado/confirmado — puede caerse si "
                "el cliente no manda el comprobante. Se reporta aparte, sin sumarlo en el "
                "'piso' oficial de venta_concretada."
            ),
        },
        "conversion_ampliada_venta_o_pedido_bot": {
            "conversaciones": int((conv["venta_concretada"] | conv["pedido_generado_bot"]).sum()),
            "pct": round(100 * (conv["venta_concretada"] | conv["pedido_generado_bot"]).mean(), 2),
            "nota": "unión de venta_concretada + pedido_generado_bot — techo más realista, pero pedido_generado_bot no confirma pago completo",
        },
        "sin_venta": {
            "conversaciones": int(conv["sin_venta"].sum()),
            "pct": round(100 * conv["sin_venta"].mean(), 2),
        },
        "venta_concretada_por_pais": (
            conv.groupby("pais")["venta_concretada"].mean().mul(100).round(2)
            .reindex(ORDEN_PAISES).dropna().to_dict()
        ),
        "venta_concretada_por_pais_advertencia": (
            "el flujo de pedido_generado_bot (Pagos uso Exclusivo ECOMMERCE) tiene "
            "0 casos fuera de Paraguay — la plantilla de pago es una transferencia "
            "bancaria en guaraníes con RUC paraguayo, específica del sistema local. "
            "El desglose por país de venta_concretada NO es comparable entre países: "
            "solo mide bien Paraguay, porque el resto de los países probablemente "
            "confirma pago por un canal/sistema que no pasa por este bot de WhatsApp."
        ),
        "venta_concretada_por_fase": (
            conv.groupby("fase")["venta_concretada"].mean().mul(100).round(2).to_dict()
        ),
    })

    # --- Proxy de "conversación -> pedido" sin tabla de pedidos real -----------
    # ts_pedido_generado/monto_pedido_gs vienen de 02_transform.py (timestamp y
    # monto del primer mensaje de agente que confirma pedido/pago, ver PEDIDO_RE/
    # MONTO_RE). Es un proxy DENTRO de la misma conversación — no cruza con un
    # sistema de pedidos real, que no existe en este CSV.
    con_monto = conv["monto_pedido_gs"].dropna()
    tiempo_a_pedido = conv["tiempo_primera_resp_a_pedido_seg"].dropna()

    # match por teléfono: clientes cuya PRIMERA conversación del mes fue
    # pre_compra y que en una conversación POSTERIOR (mismo teléfono) llegaron
    # a venta_concretada — el "pedido" acá es la conversación marcada como
    # venta concretada, no un registro de pedido real.
    cs = conv_sorted.dropna(subset=["telefono"]).copy()
    cs["es_pre_compra"] = cs["fase"] == "pre_compra"

    def primer_pre_a_primer_venta(g):
        pre = g[g["es_pre_compra"]]
        if not len(pre):
            return None
        ts_pre = pre["fecha"].iloc[0]
        venta_post = g[(g["venta_concretada"]) & (g["fecha"] > ts_pre)]
        if not len(venta_post):
            return None
        return (venta_post["fecha"].iloc[0] - ts_pre).total_seconds()

    tiempos_match_telefono = cs.groupby("telefono").apply(primer_pre_a_primer_venta, include_groups=False).dropna()

    ticket_promedio = con_monto.mean() if len(con_monto) else None
    guardar("102_proxy_pedidos", {
        "nota": (
            "Todo lo de acá abajo es un PROXY calculado sin tabla de pedidos real "
            "(no existe en este CSV) — usa señales de texto/timestamp dentro de las "
            "mismas conversaciones. Donde el prompt original pedía un cruce con "
            "pedidos reales, esto es lo más cerca que se puede llegar solo con el "
            "chat. No reemplaza un cruce real por número de pedido."
        ),
        "ticket_promedio_detectado": {
            "monto_gs": round(ticket_promedio, 0) if ticket_promedio else None,
            "conversaciones_con_monto_detectado": int(len(con_monto)),
            "nota": "extraído del texto real del bot ('Monto total: Gs. NNN') cuando aparece — NO es el ticket promedio real del negocio, es el promedio de los montos que SÍ se mencionaron en el chat",
        },
        "tiempo_primera_conversacion_a_pedido": {
            "p50_horas": round(tiempo_a_pedido.median() / 3600, 1) if len(tiempo_a_pedido) else None,
            "p90_horas": round(tiempo_a_pedido.quantile(0.9) / 3600, 1) if len(tiempo_a_pedido) else None,
            "conversaciones_medidas": int(len(tiempo_a_pedido)),
            "nota": "mide DENTRO de la misma conversación (primer mensaje del cliente -> confirmación de pedido del bot/agente) — subestima el caso de un cliente que vuelve en otro chat días después a comprar",
        },
        "match_telefono_pre_compra_a_venta": {
            "clientes_con_conversion_posterior": int(len(tiempos_match_telefono)),
            "tiempo_promedio_horas": round(tiempos_match_telefono.mean() / 3600, 1) if len(tiempos_match_telefono) else None,
            "nota": "clientes (por teléfono, solo WhatsApp) cuya primera conversación pre_compra fue seguida por OTRA conversación posterior marcada venta_concretada — el 'pedido' acá es una conversación tipificada así, no un registro de pedido real",
        },
        "revenue_potencial_perdido_proxy": {
            "monto_gs": round(ticket_promedio * conv["sin_venta"].sum(), 0) if ticket_promedio else None,
            "formula": "ticket_promedio_detectado * conversaciones_sin_venta",
            "nota": "ESTIMACIÓN GRUESA, no un cálculo de negocio: multiplica el ticket promedio detectado en texto por la cantidad de conversaciones sin_venta. No considera que muchas de esas conversaciones nunca iban a comprar igual (consultas informativas, etc.) — es un techo, no una proyección real.",
        },
    })

    # --- Lo que el prompt pide pero este CSV NO permite calcular ---------------
    guardar("00_limitaciones_dataset", {
        "nota": (
            "chats-junio.csv es la ÚNICA fuente disponible. Estas secciones del "
            "prompt reconstruido requieren datos que no están en este CSV y NO se "
            "calculan (para no inventar números):"
        ),
        "cruce_chats_pedidos_reales": "resuelto parcialmente: conversation_state trae la clasificación de venta concretada hecha por el propio agente (ver 101_conversion.json) — no requiere tabla de pedidos aparte.",
        "tiempo_conversacion_a_pedido": "resuelto como PROXY en 102_proxy_pedidos.json (tiempo_primera_conversacion_a_pedido) — mide dentro de la misma conversación, no cruza con un sistema de pedidos real que no existe en este CSV.",
        "match_telefono_con_pedidos": "resuelto como PROXY en 102_proxy_pedidos.json (match_telefono_pre_compra_a_venta) — usa venta_concretada de una conversación posterior del mismo teléfono como sustituto de 'pedido real', no un cruce contra un sistema de pedidos.",
        "revenue_perdido": "resuelto como ESTIMACIÓN GRUESA en 102_proxy_pedidos.json (revenue_potencial_perdido_proxy), usando el monto que el propio bot menciona en el texto ('Monto total: Gs. NNN') cuando aparece — no es el ticket promedio real del negocio, y la fórmula asume que toda conversación sin_venta era una venta perdida, lo cual sobreestima.",
        "productos_categorias_por_keyword": "resuelto por aproximación de texto en 06_categorias_producto.json y 93b_marcas_cross_sell.json (celular, audio, tv, gaming, etc.) — sigue sin ser un catálogo real producto->categoría, es detección de palabra clave sobre el texto del cliente.",
        "deep_dive_celulares_por_modelo": "resuelto: 08_productos_consultados.json extrae el nombre real de producto (modelo, color, capacidad) del texto del bot cuando responde una consulta de stock — no requiere catálogo aparte porque el bot ya lo trae en su respuesta. Cubre solo las conversaciones donde el bot llegó a identificar un producto puntual.",
        "conversaciones_abiertas_cerradas": "sigue sin resolver: conversation_state no tiene ningún valor de abierto/cerrado en los 138 estados distintos de junio — no es un dato que este CSV registre, y no hay señal de texto confiable para inferirlo tampoco.",
    })

    print("\nListo. Solo estos JSON van al chat — el parquet se queda local.")


if __name__ == "__main__":
    main()
