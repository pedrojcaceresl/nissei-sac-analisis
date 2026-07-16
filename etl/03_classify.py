"""
03_classify.py — aplica config/taxonomias.yaml sobre TODAS las conversaciones.
Determinístico, no usa LLM. Imprime cobertura para que sepas si la taxonomía
necesita otra vuelta (volver a 00 con los mensajes "sin clasificar").
Uso: python 03_classify.py
Salida: data/03_clasificadas.parquet
"""
import re
from pathlib import Path
import yaml
import pandas as pd
from _util import requerir_archivo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CONFIG = ROOT / "config" / "taxonomias.yaml"

# Horario hábil asumido para el cálculo de SLA hábil (documentado en README/prompt
# como supuesto a definir). Nissei atiende local + online, se asume 8-22h todos los
# días del período — ajustar acá si el negocio confirma otro horario real.
HORA_INICIO_HABIL = 8
HORA_FIN_HABIL = 22

# Umbral para considerar "loop de menú" una fricción real y no el flujo normal del
# bot: la mediana de mensajes automáticos antes de un agente humano es 5 en este
# dataset, así que 3+ (la definición original del yaml) marca casi TODO. Se usa
# un umbral más alto (~mean+2*std) para aislar los casos realmente anómalos.
UMBRAL_LOOP_MENU = 10

# Definición de conversión: conversation_state trae la clasificación de venta
# hecha por el propio agente/sistema — NO se infiere del texto. Se probó un
# proxy por regex (número de pedido / datos de transferencia en el texto) y
# se descartó: solo coincidía con el 33% de las conversaciones que el sistema
# marca como venta concretada, y el 81% de sus matches no correspondían a una
# venta real (ver out/exploracion/00b_hallazgos.md sección 0). Los valores de
# conversation_state varían por sub-canal (WEB/EMAP/Danesa/genérico), por eso
# se matchea por prefijo en vez de una lista cerrada.
ESTADOS_SIN_VENTA = {"sin venta / sin interés", "decidió no comprar",
                      "error de compra (cliente)"}

# "Pagos uso Exclusivo ECOMMERCE": estado que usa el flujo 100% bot cuando un
# pedido se crea y se envía el seguimiento de pago por WhatsApp (plantilla
# "Hemos recibido tu pedido N.º..." + datos de transferencia), SIN que un
# agente humano lo retipifique después como "Venta concretada". Confirmado
# sobre texto real: 1.113 conversaciones, 100% categoría "Ventas", 651/1.113
# nunca escalaron a un humano. Es un pedido generado, no necesariamente una
# venta ya confirmada (puede cancelarse si no llega el comprobante) — se
# reporta aparte de venta_concretada, no mezclado.
ESTADO_PEDIDO_BOT = "pagos uso exclusivo ecommerce"


def es_venta_concretada(estado) -> bool:
    return isinstance(estado, str) and estado.strip().lower().startswith("venta concretada")


def es_sin_venta(estado) -> bool:
    return isinstance(estado, str) and estado.strip().lower() in ESTADOS_SIN_VENTA


def es_pedido_generado_bot(estado) -> bool:
    return isinstance(estado, str) and estado.strip().lower() == ESTADO_PEDIDO_BOT


def cargar_taxonomia():
    return yaml.safe_load(CONFIG.read_text())


def clasificar(texto: str, patrones: dict) -> list[str]:
    if pd.isna(texto) or not texto:
        return []
    t = texto.lower()
    return [k for k, regs in patrones.items()
            if any(re.search(r, t) for r in ([regs] if isinstance(regs, str) else regs))]


def contiene_alguno(texto, patrones: list[str]) -> bool:
    if pd.isna(texto) or not texto:
        return False
    t = texto.lower()
    return any(re.search(r, t) for r in patrones)


def segundos_habiles(inicio, fin) -> float | None:
    """Segundos transcurridos entre `inicio` y `fin` contando solo el tramo
    HORA_INICIO_HABIL–HORA_FIN_HABIL de cada día (heurística simple, no festivos)."""
    if pd.isna(inicio) or pd.isna(fin) or fin <= inicio:
        return None
    total = 0.0
    cur = inicio
    while cur.normalize() <= fin.normalize():
        dia_inicio = cur.replace(hour=HORA_INICIO_HABIL, minute=0, second=0, microsecond=0)
        dia_fin = cur.replace(hour=HORA_FIN_HABIL, minute=0, second=0, microsecond=0)
        ventana_inicio = max(cur, dia_inicio)
        ventana_fin = min(fin, dia_fin)
        if ventana_fin > ventana_inicio:
            total += (ventana_fin - ventana_inicio).total_seconds()
        cur = (cur.normalize() + pd.Timedelta(days=1))
        if cur > fin:
            break
    return total


# --- Vocabulario real de productos (para detectar menciones en lenguaje
# natural del cliente) ------------------------------------------------------
# NO es un catálogo inventado: se construye a partir de los nombres de
# producto que el propio bot/agente de Nissei ya cotizó dentro de ESTE mismo
# dataset (producto_consultado, de 02_transform.py — viene de la plantilla de
# stock o de una cotización inline). Se normaliza sacando color/capacidad
# ("Apple iPhone 17 Pro Max A3257 Dual 256 GB - Silver" -> "Apple iPhone 17
# Pro Max"), se cuenta frecuencia, y solo entran al vocabulario los modelos
# que aparecieron 3+ veces (para no armar el vocabulario con un typo/ruido de
# una sola mención). Después se busca ese mismo texto normalizado dentro de
# texto_cliente — así "tienen stock de iphone 17 pro max?" también cuenta,
# aunque esa conversación nunca haya llegado a la plantilla de stock del bot.
CAPACIDAD_RE = re.compile(r"\b\d+\s*(GB|TB|MB)(/\d+\s*(GB|TB|MB))?\b", re.IGNORECASE)
CODIGO_MODELO_RE = re.compile(r"\b[A-Z]{1,4}[-\s]?\d{3,6}[A-Z0-9/.]*\b")
MIN_MENCIONES_VOCABULARIO = 3
MIN_LARGO_MODELO_BASE = 5


def modelo_base(nombre_producto):
    if not isinstance(nombre_producto, str) or not nombre_producto:
        return None
    base = nombre_producto.split(" - ")[0]
    base = CAPACIDAD_RE.sub("", base)
    base = CODIGO_MODELO_RE.sub("", base)
    base = re.sub(r"\b(dual|5g|esim|wifi|bt|bluetooth)\b", "", base, flags=re.IGNORECASE)
    base = re.sub(r"\s{2,}", " ", base).strip(" -/")
    return base if len(base) >= MIN_LARGO_MODELO_BASE else None


def construir_vocabulario_y_regex(conv: pd.DataFrame):
    modelos = conv["producto_consultado"].map(modelo_base).dropna()
    # el mismo modelo aparece con distinta mayúscula/minúscula según la fuente
    # (plantilla de stock vs. cotización inline en MAYÚSCULAS) — se agrupa
    # case-insensitive para no contar "Apple iPhone 17" y "APPLE IPHONE 17"
    # como dos modelos separados; se muestra la variante más frecuente.
    clave = modelos.str.lower()
    conteo = clave.value_counts()
    etiqueta_por_clave = modelos.groupby(clave).agg(lambda s: s.value_counts().idxmax())
    claves_validas = conteo[conteo >= MIN_MENCIONES_VOCABULARIO].index
    vocabulario = etiqueta_por_clave.loc[claves_validas].tolist()
    if not vocabulario:
        return [], None
    vocabulario_ordenado = sorted(vocabulario, key=len, reverse=True)  # más específico primero
    patron = re.compile(
        "|".join(re.escape(v) for v in vocabulario_ordenado), re.IGNORECASE
    )
    return vocabulario_ordenado, patron


def productos_mencionados(texto_cliente, patron, mapa_canonico):
    # patron.findall devuelve el substring tal cual aparece en texto_cliente
    # (mayúscula/minúscula del CLIENTE, no del vocabulario) — se normaliza al
    # label canónico del vocabulario para no duplicar por variación de tipeo.
    if patron is None or not isinstance(texto_cliente, str) or not texto_cliente:
        return []
    encontrados = patron.findall(texto_cliente)
    canonicos = {mapa_canonico.get(m.strip().lower(), m.strip()) for m in encontrados if m and m.strip()}
    return sorted(canonicos)


def ignora_producto(sku, respuesta_texto) -> bool:
    """Proxy heurístico de la fricción 'agente ignora la referencia de producto':
    el cliente trajo un SKU (Ref: NNNN) y la primera respuesta humana es corta y
    no menciona ese código. No es una detección semántica real (necesitaría el
    catálogo), es una aproximación sobre texto."""
    if not isinstance(sku, str) or not isinstance(respuesta_texto, str):
        return False
    return len(respuesta_texto) < 80 and sku.lower() not in respuesta_texto.lower()


def main():
    requerir_archivo(DATA / "02_conversaciones.parquet", "Corré primero: python etl/02_transform.py")
    requerir_archivo(CONFIG, "Falta config/taxonomias.yaml — corré etl/00_bootstrap_taxonomia.py y armá la taxonomía primero (ver README.md sección 4, Paso 0).")
    conv = pd.read_parquet(DATA / "02_conversaciones.parquet")
    tax = cargar_taxonomia()

    conv["venta_concretada"] = conv["estado"].map(es_venta_concretada)
    conv["sin_venta"] = conv["estado"].map(es_sin_venta)
    conv["pedido_generado_bot"] = conv["estado"].map(es_pedido_generado_bot)

    conv["intenciones"] = conv["texto_cliente"].map(
        lambda t: clasificar(t, tax["intencion"])
    )

    def fase(intenciones):
        grupos = tax["fase_journey"]
        if any(i in grupos.get("post_compra", []) for i in intenciones):
            return "post_compra"
        pre = any(i in grupos.get("pre_compra", []) for i in intenciones)
        proc = any(i in grupos.get("en_proceso", []) for i in intenciones)
        if pre and proc:
            return "mixto"
        if pre:
            return "pre_compra"
        if proc:
            return "en_proceso"
        return "indeterminado" if intenciones == [] else "exploratorio"

    conv["fase"] = conv["intenciones"].map(fase)

    def fuente(primer_msg):
        if pd.isna(primer_msg) or not primer_msg:
            return "sin_referencia_web"
        t = primer_msg.lower()
        for nombre, patron in tax["fuente_trafico"].items():
            if re.search(patron, t):
                return nombre
        return "sin_referencia_web"

    conv["fuente"] = conv["primer_msg_cliente"].map(fuente)

    conv["menciona_competencia"] = conv["texto_cliente"].map(
        lambda t: [c for c in tax["competencia"] if isinstance(t, str) and re.search(c, t.lower())]
    )

    conv["marcas"] = conv["texto_cliente"].map(lambda t: clasificar(t, tax["marca"]))
    conv["categorias_producto"] = conv["texto_cliente"].map(lambda t: clasificar(t, tax["categoria_producto"]))

    vocabulario, patron_productos = construir_vocabulario_y_regex(conv)
    mapa_canonico = {v.lower(): v for v in vocabulario}
    conv["productos_mencionados_cliente"] = conv["texto_cliente"].map(
        lambda t: productos_mencionados(t, patron_productos, mapa_canonico)
    )
    conv["reclamos_cx"] = conv["texto_cliente"].map(lambda t: clasificar(t, tax["reclamo_cx"]))
    conv["problema_tecnico"] = conv["texto_cliente"].map(
        lambda t: contiene_alguno(t, tax["problema_tecnico"])
    )

    # fricciones (ver taxonomias.yaml: friccion.*)
    conv["friccion_loop_menu"] = conv["n_automatico_antes_humano"] >= UMBRAL_LOOP_MENU
    conv["friccion_ignora_producto"] = conv.apply(
        lambda r: ignora_producto(r["primer_sku_cliente"], r["respuesta_humano_texto"]), axis=1
    )

    # solicitud y reacción a pedido de reseña Google
    conv["solicito_resena"] = conv["texto_agente"].map(
        lambda t: contiene_alguno(t, tax["solicitud_resena"])
    )

    def reaccion(row):
        if not row["solicito_resena"]:
            return "no_aplica"
        if pd.isna(row["texto_post_resena"]) or not row["texto_post_resena"]:
            return "silencio"
        cats = clasificar(row["texto_post_resena"], tax["reaccion_resena"])
        return cats[0] if cats else "otra_respuesta"

    conv["reaccion_resena"] = conv.apply(reaccion, axis=1)

    # SLA hábil: solo tiene sentido si escaló a un agente humano (si lo resolvió
    # el bot, no hay "espera de agente" que descontar por horario).
    conv["sla_habil_seg"] = conv.apply(
        lambda r: segundos_habiles(r["ts_primer_msg_cliente"], r["ts_primera_respuesta_humano"])
        if r["escalo_a_humano"] else None,
        axis=1,
    )

    # Proxy de "tiempo entre primera conversación y pedido": NO hay una tabla
    # de pedidos separada de la conversación (ver 00_limitaciones_dataset.json),
    # así que se mide DENTRO de la misma conversación: primer mensaje del
    # cliente -> primer mensaje del agente que confirma pedido/pago
    # (ts_pedido_generado, calculado en 02_transform.py). Subestima el caso real
    # de un cliente que consulta en un chat y compra en otro días después — eso
    # se cubre aparte con el cruce por teléfono más abajo en 04_aggregate.py.
    conv["tiempo_primera_resp_a_pedido_seg"] = (
        (conv["ts_pedido_generado"] - conv["ts_primer_msg_cliente"]).dt.total_seconds()
    )
    conv.loc[conv["tiempo_primera_resp_a_pedido_seg"] < 0, "tiempo_primera_resp_a_pedido_seg"] = None

    out = DATA / "03_clasificadas.parquet"
    conv.to_parquet(out)

    print(f"-> {out}\n")
    print(f"vocabulario de productos (real, derivado del propio catálogo cotizado): {len(vocabulario)} modelos")
    print(f"conversaciones con producto mencionado en lenguaje natural: {(conv['productos_mencionados_cliente'].map(len) > 0).sum():,}")
    print(f"venta_concretada: {conv['venta_concretada'].sum():,} ({conv['venta_concretada'].mean():.2%})")
    print(f"sin_venta: {conv['sin_venta'].sum():,} ({conv['sin_venta'].mean():.2%})")
    print("\nCobertura (para decidir si hay que iterar la taxonomía):")
    print(f"  sin intención detectada: "
          f"{(conv['intenciones'].map(len) == 0).mean():.1%}")
    print(f"  fase = indeterminado: {(conv['fase'] == 'indeterminado').mean():.1%}")
    print(f"  fuente = sin_referencia_web: "
          f"{(conv['fuente'] == 'sin_referencia_web').mean():.1%}")
    print(
        "\nSi 'indeterminado' o 'sin intención' te parece muy alto (>15-20%),\n"
        "volvé a 00_bootstrap_taxonomia.py pero muestreando específicamente\n"
        "las conversaciones sin clasificar, y ampliá config/taxonomias.yaml."
    )


if __name__ == "__main__":
    main()
