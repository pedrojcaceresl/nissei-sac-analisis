"""
02_transform.py — pasa de nivel-mensaje a nivel-conversación. Limpia teléfono,
saca país, arma el texto concatenado del cliente por conversación. Todavía
NO clasifica intención/fase/fuente — eso es 03.
Uso: python 02_transform.py
Salida: data/02_conversaciones.parquet
"""
import re
from pathlib import Path
import pandas as pd
from _util import requerir_archivo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

PREFIJOS = {"595": "Paraguay", "55": "Brasil", "54": "Argentina",
            "34": "España", "591": "Bolivia", "598": "Uruguay"}

# id_channel es un identificador de cuenta, no siempre un teléfono: en
# instagram/facebook es un ID interno de 15-17 dígitos (no un E.164 real,
# que tiene máximo 15), mientras que en whatsapp sí es el teléfono real
# (11-14 dígitos). Ver out/exploracion/00b_hallazgos.md sección 3b — el
# cruce longitud×canal confirmó 100% whatsapp para 11-14 dígitos y 100%
# instagram/facebook para 15-17. Por eso el país solo se infiere del
# teléfono cuando el canal es whatsapp.
CANALES_CON_TELEFONO = {"whatsapp"}
SIN_TELEFONO = "Sin dato (canal sin teléfono)"


def parsear_telefono(id_channel: pd.Series) -> pd.Series:
    def fix(v):
        if pd.isna(v):
            return None
        v = str(v).replace(",", ".")
        try:
            return str(int(float(v)))
        except ValueError:
            return re.sub(r"\D", "", v)
    return id_channel.map(fix)


def pais(tel, canal):
    if canal not in CANALES_CON_TELEFONO:
        return SIN_TELEFONO
    if not tel:
        return "Otros"
    for pref, nombre in PREFIJOS.items():
        if tel.startswith(pref):
            return nombre
    return "Otros"


SKU_RE = re.compile(r"ref:?\s*([a-z0-9-]+)", re.IGNORECASE)
RESENA_RE = re.compile(r"rese[ñn]a", re.IGNORECASE)

# validado sobre texto real en out/exploracion/00b_hallazgos.md sección 0:
# plantillas del bot "Actualización de pedido #...", "Hemos recibido tu
# pedido N.º...", "Datos para transferencia: ALIAS:...". Se usa acá (no solo
# en 03_classify.py) porque necesitamos el TIMESTAMP exacto del mensaje que
# matchea, no solo si matchea en algún punto de la conversación — para poder
# medir "tiempo entre primer mensaje del cliente y confirmación de pedido".
PEDIDO_RE = re.compile(
    r"pedido[^\d]{0,10}\d{5,}|pago\s*(est[aá]|fue)\s*confirmado|"
    r"pagamento\s*(est[aá]|foi)\s*confirmado|datos para transferencia|alias:\s*\S",
    re.IGNORECASE,
)
MONTO_RE = re.compile(r"monto total:\s*gs\.?\s*([\d.]+)", re.IGNORECASE)


def primer_sku(texto):
    if not isinstance(texto, str):
        return None
    m = SKU_RE.search(texto)
    return m.group(1) if m else None


# cuando el bot responde una consulta de stock, repite el NOMBRE COMPLETO del
# producto entre asteriscos justo antes de "Aquí te detallo el stock..." /
# "Estoque disponível:" — es el propio catálogo interno hablando, no una
# inferencia nuestra. Validado sobre 200k mensajes reales: 2,64% de hit rate,
# sin ruido salvo fichas de producto vacías (filtradas por longitud mínima).
PRODUCTO_RE = re.compile(
    r"\*[\s​]*([^*]{3,120}?)\*\s*\*\s*"
    r"(?:aqu[ií] te detallo el stock|estoque dispon[ií]vel|veja o produto|ver el producto)",
    re.IGNORECASE,
)


def producto_consultado(texto_agente):
    if not isinstance(texto_agente, str):
        return None
    m = PRODUCTO_RE.search(texto_agente)
    if not m:
        return None
    nombre = m.group(1).strip()
    return nombre if len(nombre) >= 6 else None


# canal B2B/corporativo: el agente abre con "Bienvenido a *Nissei Empresas*"
# — segmento aparte del resto (retail), atendido por un equipo específico.
# Validado sobre texto real: 1.613 conversaciones, 6 agentes dedicados.
NISSEI_EMPRESAS_RE = re.compile(r"nissei empresas", re.IGNORECASE)


def es_b2b(texto_agente):
    return isinstance(texto_agente, str) and bool(NISSEI_EMPRESAS_RE.search(texto_agente))


# el agente cotiza inline "código- PRODUCTO- precio gs" (frecuente en el canal
# B2B pero no exclusivo) — segunda fuente de producto/SKU/precio, más rica
# que la plantilla de stock (PRODUCTO_RE) porque trae precio junto. Se usa
# como FALLBACK de producto_consultado cuando la plantilla no matchea, nunca
# se mezcla con monto_pedido_gs (eso es precio de PEDIDO CONFIRMADO, esto es
# precio COTIZADO — son cosas distintas, no todo lo cotizado se compra).
COTIZACION_RE = re.compile(
    r"(\d{5,7})\s*-\s*([A-ZÁÉÍÓÚÑ][^\n]{5,150}?)-\s*([\d.]{4,})\s*gs\b", re.IGNORECASE
)


def cotizacion(texto_agente):
    if not isinstance(texto_agente, str):
        return None, None, None
    m = COTIZACION_RE.search(texto_agente)
    if not m:
        return None, None, None
    return m.group(1), m.group(2).strip(), float(m.group(3).replace(".", ""))


# la plantilla de confirmación de pedido trae "Tipo de envío: <texto libre> -"
# — se normaliza a 3 baldes (envío a domicilio / retiro en tienda / retiro
# eLocker) porque el texto libre tiene muchas variantes del mismo concepto
# (ej. "Envío Regular", "ENVIO GRATIS", "Retiro en tienda C.D.E.", "Retiro
# Elocker Nissei Asuncion"). Validado sobre texto real, ver 06_insights.
TIPO_ENVIO_RE = re.compile(r"tipo de env[ií]o:\s*([^\r\n|]+?)\s*(?:[-|]|$)", re.IGNORECASE)


def tipo_envio(texto_agente):
    if not isinstance(texto_agente, str):
        return None
    m = TIPO_ENVIO_RE.search(texto_agente)
    if not m:
        return None
    raw = m.group(1).lower()
    if "elocker" in raw or "e-locker" in raw:
        return "retiro_elocker"
    if "retiro" in raw:
        return "retiro_tienda"
    return "envio_domicilio"


# "Continuar Conversación - Estado: X · Destino Cola: <área> · Derivado por: Y"
# — a qué área interna deriva el agente cuando pasa el caso. Valores ya son
# categorías limpias del propio sistema (Ventas Online, Atención al Cliente,
# Admin. Ecommerce, etc.), no hace falta normalizar.
DESTINO_COLA_RE = re.compile(r"destino cola:\s*([^·\r\n]+)", re.IGNORECASE)


def destino_derivacion(texto_agente):
    if not isinstance(texto_agente, str):
        return None
    m = DESTINO_COLA_RE.search(texto_agente)
    return m.group(1).strip() if m else None


def señales_por_conversacion(g: pd.DataFrame) -> pd.Series:
    """Recorre los mensajes de UNA conversación en orden cronológico para sacar
    señales que dependen de secuencia (no se pueden calcular con un solo groupby.agg):
    escalamiento a humano, largo del loop de bot, y reacción a pedido de reseña.
    """
    g = g.sort_values("msg_date")
    bot_cliente = g[(g["direccion"] == 0) & (g["type"] == "text")]
    humano_mask = (g["direccion"] == 0) & (g["automatic"] == 0) & (g["note"] == 0) & (g["type"] == "text")

    escalo = bool(humano_mask.any())
    if escalo:
        idx_humano = g.index[humano_mask][0]
        previos = g.loc[:idx_humano].iloc[:-1]
        n_auto_antes = int(((previos["direccion"] == 0) & (previos["automatic"] == 1)).sum())
        respuesta_humano_texto = g.loc[idx_humano, "text"]
        ts_respuesta_humano = g.loc[idx_humano, "msg_date"]
    else:
        n_auto_antes = int(((g["direccion"] == 0) & (g["automatic"] == 1)).sum())
        respuesta_humano_texto = None
        ts_respuesta_humano = pd.NaT

    resena_mask = bot_cliente["text"].fillna("").str.contains(RESENA_RE)
    texto_post_resena = None
    if resena_mask.any():
        ts_resena = bot_cliente.loc[resena_mask, "msg_date"].iloc[0]
        posteriores = g[(g["direccion"] == 1) & (g["type"] == "text") & (g["msg_date"] > ts_resena)]
        if len(posteriores):
            texto_post_resena = posteriores["text"].iloc[0]

    cliente = g[(g["direccion"] == 1) & (g["type"] == "text")]
    ts_primer_cliente = cliente["msg_date"].min() if len(cliente) else pd.NaT

    # primer mensaje del AGENTE (bot o humano) que confirma pedido/pago —
    # timestamp real, no solo "aparece en algún lado del texto concatenado".
    agente_msgs = g[(g["direccion"] == 0) & (g["type"] == "text")].sort_values("msg_date")
    pedido_mask = agente_msgs["text"].fillna("").str.contains(PEDIDO_RE)
    ts_pedido_generado = pd.NaT
    monto_pedido = None
    if pedido_mask.any():
        ts_pedido_generado = agente_msgs.loc[pedido_mask, "msg_date"].iloc[0]
        for texto in agente_msgs["text"].fillna(""):
            m = MONTO_RE.search(texto)
            if m:
                monto_pedido = float(m.group(1).replace(".", ""))
                break

    return pd.Series({
        "escalo_a_humano": escalo,
        "n_automatico_antes_humano": n_auto_antes,
        "respuesta_humano_texto": respuesta_humano_texto,
        "ts_primer_msg_cliente": ts_primer_cliente,
        "ts_primera_respuesta_humano": ts_respuesta_humano,
        "texto_post_resena": texto_post_resena,
        "ts_pedido_generado": ts_pedido_generado,
        "monto_pedido_gs": monto_pedido,
    })


def main():
    requerir_archivo(DATA / "01_raw.parquet", "Corré primero: python etl/01_extract.py <tu_archivo>")
    df = pd.read_parquet(DATA / "01_raw.parquet")
    df["telefono"] = parsear_telefono(df["id_channel"])
    df["pais"] = [pais(t, c) for t, c in zip(df["telefono"], df["msg_channel"])]
    # en instagram/facebook, id_channel es un ID de cuenta, no un teléfono real
    # (ver PREFIJOS/pais() arriba) — se limpia acá para que clientes_unicos, FCR
    # y journey_recurrente (todos agrupan por "telefono") no mezclen ese ID con
    # teléfonos de WhatsApp reales.
    df.loc[~df["msg_channel"].isin(CANALES_CON_TELEFONO), "telefono"] = None

    msgs_cliente = df[(df["direccion"] == 1) & (df["type"] == "text")]
    texto_cliente = (
        msgs_cliente.sort_values("msg_date")
        .groupby("conversation_id")["text"]
        .apply(lambda s: " ".join(s.dropna()))
    )
    primer_msg_cliente = (
        msgs_cliente.sort_values("msg_date")
        .groupby("conversation_id")["text"].first()
    )

    msgs_agente = df[(df["direccion"] == 0) & (df["type"] == "text")]
    texto_agente = (
        msgs_agente.sort_values("msg_date")
        .groupby("conversation_id")["text"]
        .apply(lambda s: " ".join(s.dropna()))
    )
    # % real de mensajes de agente marcados como plantilla por el propio sistema
    # (columna `template`), para reemplazar el proxy de texto-exactamente-repetido
    # que se usaba antes por no tener esto disponible a nivel conversación.
    pct_template_agente = msgs_agente.groupby("conversation_id")["template"].mean()

    conv = df.groupby("conversation_id").agg(
        pais=("pais", "first"),
        telefono=("telefono", "first"),
        msg_channel=("msg_channel", "first"),
        agente=("user_nombre", "last"),
        categoria=("conversation_category", "first"),
        estado=("conversation_state", "last"),
        time_first_answer=("time_first_answer", "first"),
        time_total=("time_total", "first"),
        time_espera_total=("time_espera_total", "first"),
        nps=("nps", "max"),
        n_msgs=("_id", "count"),
        algun_automatico=("automatic", "max"),
        fecha=("conversacion_date", "first"),
    )
    conv["texto_cliente"] = texto_cliente
    conv["primer_msg_cliente"] = primer_msg_cliente
    conv["texto_agente"] = texto_agente
    conv["primer_sku_cliente"] = conv["primer_msg_cliente"].map(primer_sku)
    conv["producto_consultado"] = conv["texto_agente"].map(producto_consultado)
    _cotiz = conv["texto_agente"].map(cotizacion)
    conv["sku_cotizado"] = _cotiz.map(lambda t: t[0])
    conv["producto_cotizado"] = _cotiz.map(lambda t: t[1])
    conv["precio_cotizado_gs"] = _cotiz.map(lambda t: t[2])
    # fallback: si la plantilla de stock no trajo producto, usar el de la cotización inline
    conv["producto_consultado"] = conv["producto_consultado"].fillna(conv["producto_cotizado"])
    conv["es_b2b"] = conv["texto_agente"].map(es_b2b)
    conv["tipo_envio"] = conv["texto_agente"].map(tipo_envio)
    conv["destino_derivacion"] = conv["texto_agente"].map(destino_derivacion)
    conv["pct_msgs_template"] = pct_template_agente

    señales = df.groupby("conversation_id", group_keys=False).apply(
        señales_por_conversacion, include_groups=False
    )
    conv = conv.join(señales)

    out = DATA / "02_conversaciones.parquet"
    conv.to_parquet(out)
    print(f"{len(conv):,} conversaciones -> {out}")
    print(conv["pais"].value_counts())


if __name__ == "__main__":
    main()
