"""
00b_explorar.py — exploratorio, NO productivo. No se integra al pipeline 00-04
y no escribe nada en data/ ni pisa nada en out/agregados/.

Objetivo: responder con evidencia real de chats-updated.xlsx (re-export con
teléfono como texto) las preguntas abiertas antes de tocar taxonomias.yaml
o escribir el paso 05_indicadores:
  1) ¿el re-export arregló el teléfono truncado?
  2) ¿qué señal de texto sirve como proxy de "compra confirmada"?
  3) ¿qué prefijos telefónicos hay adentro del bucket "Otros"?
  4) ¿qué % de nulos hay por columna y qué default corresponde a cada una?

Uso: .venv/bin/python 00b_explorar.py
Salida: out/exploracion/00b_hallazgos.md

Cachea la carga cruda en out/exploracion/_cache_raw.parquet la primera vez
(openpyxl es lento con 145MB) — si el xlsx no cambió de mtime, reusa el cache.
"""
import re
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT / "input" / "chats-updated.xlsx"
OUT_DIR = ROOT / "out" / "exploracion"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CACHE = OUT_DIR / "_cache_raw.parquet"
CACHE_MTIME = OUT_DIR / "_cache_raw.mtime"

# mismos dtypes que 01_extract.py, sin forzar id_channel (ahí está el fix a validar)
DTYPES = {
    "msg_source": "category", "msg_channel": "category",
    "direccion": "int8", "note": "int8",
    "template": "int8", "automatic": "int8", "type": "category",
    "text": "string", "conversation_id": "int64",
    "conversation_category": "category", "conversation_state": "category",
    "user_nombre": "category",
}

COLUMNAS_NULOS = {
    "texto": ["text", "obs"],
    "categorica": ["conversation_category", "conversation_state", "user_nombre"],
    "numerica_tiempo": ["time_first_answer", "time_total", "time_espera_total",
                         "time_gestion", "time_prom", "time_espera_prom",
                         "time_gestion_total"],
    "numerica_otra": ["nps", "reply_msg_id"],
}

PREFIJOS_CONOCIDOS = {"595": "Paraguay", "55": "Brasil", "54": "Argentina"}

# candidatos a prefijo de país (código de llamada internacional, sin el "+")
# para clasificar lo que hoy cae en "Otros"
PREFIJOS_CANDIDATOS = {
    "56": "Chile", "598": "Uruguay", "591": "Bolivia", "51": "Perú",
    "57": "Colombia", "52": "México", "1": "EEUU/Canadá", "34": "España",
    "593": "Ecuador", "58": "Venezuela",
}

# ---------- señal (1): número de pedido / pago confirmado, con contexto ----------
# se ancla a frases, no a un número suelto, y se excluye explícitamente
# cualquier mensaje que sea una ficha de producto (Ref: / catalog/product)
PEDIDO_CONTEXTO_RE = re.compile(
    r"(tu |el )?pedido\s*n?[ºo°]?\s*#?\s*\d{5,}|"
    r"pago\s*(est[aá]|fue)\s*confirmado|"
    r"pagamento\s*(est[aá]|foi)\s*confirmado|"
    r"procesando tu pedido|processando (o )?seu pedido",
    re.IGNORECASE,
)
PRODUCTO_FICHA_RE = re.compile(r"ref:\s*[a-z0-9-]+|catalog/product/view", re.IGNORECASE)

# ---------- señal (2): confirmación del cliente, ampliada con transferencia ----------
COMPRA_CLIENTE_RE = re.compile(
    r"ya (compr[eé]|pagu[eé]|transfer[ií]|deposit[eé])|"
    r"transferencia (hecha|realizada|ya (hecha|hice))|"
    r"listo,? (ya )?(hice|hize) el pedido|"
    r"j[aá] (comprei|paguei|fiz o pedido|transferi|depositei)",
    re.IGNORECASE,
)

# ---------- señal (3): agente instruyendo pago real, con contexto más estricto ----------
# la v1 de esta señal (regex suelto de dígitos-con-guion) matcheaba códigos de
# modelo de producto (ej. "010-02810-00" de un reloj Garmin) — se descarta y se
# ancla a "datos para transferencia" / "ALIAS" / URL real de checkout, que es
# el patrón genuino visto en la señal (1) ("Datos para transferencia: ALIAS: ...").
CHECKOUT_URL_RE = re.compile(r"nissei\.com/\w+/(checkout|pago|payment)", re.IGNORECASE)
PAGO_AGENTE_RE = re.compile(
    r"datos para transferencia|alias:\s*\S|"
    r"(para pagar por transferencia|transfer[ií] a la cuenta|dep[oó]sito a la cuenta)|"
    r"el link de pago es|aqu[ií] (est[aá] el|tienes el) link de pago",
    re.IGNORECASE,
)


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


def pais(tel):
    if not tel:
        return "Otros"
    for pref, nombre in PREFIJOS_CONOCIDOS.items():
        if tel.startswith(pref):
            return nombre
    return "Otros"


def prefijo_candidato(tel):
    if not tel:
        return None
    for pref in sorted(PREFIJOS_CANDIDATOS, key=len, reverse=True):
        if tel.startswith(pref):
            return pref
    return tel[:2] if len(tel) >= 2 else tel


def cargar_df() -> pd.DataFrame:
    xlsx_mtime = str(XLSX.stat().st_mtime)
    if CACHE.exists() and CACHE_MTIME.exists() and CACHE_MTIME.read_text() == xlsx_mtime:
        print(f"Usando cache {CACHE}...")
        return pd.read_parquet(CACHE)
    print(f"Leyendo {XLSX} (puede tardar varios minutos por el tamaño)...")
    df = pd.read_excel(XLSX, dtype=DTYPES, engine="openpyxl")
    df.to_parquet(CACHE)
    CACHE_MTIME.write_text(xlsx_mtime)
    return df


def seccion_nulos(df: pd.DataFrame, n_filas: int) -> list[str]:
    lines = ["## 4. Nulos/vacíos por columna\n"]
    defaults = {
        "texto": 'texto vacío `""`',
        "categorica": '`"Sin dato"` explícito (no se descarta la fila)',
        "numerica_tiempo": "excluir de promedios/percentiles, reportar % excluido",
        "numerica_otra": "excluir del promedio (ej. NPS)",
    }
    for grupo, cols in COLUMNAS_NULOS.items():
        lines.append(f"### {grupo} — default: {defaults[grupo]}\n")
        lines.append("| Columna | % nulos | Nulos (n) |")
        lines.append("|---|---|---|")
        for col in cols:
            if col not in df.columns:
                lines.append(f"| {col} | (no está en el archivo) | - |")
                continue
            nulos = int(df[col].isna().sum())
            pct = nulos / n_filas * 100
            lines.append(f"| {col} | {pct:.2f}% | {nulos:,} |")
        lines.append("")
    return lines


def main():
    t0 = time.time()
    df = cargar_df()
    print(f"{len(df):,} filas cargadas en {time.time()-t0:.0f}s")

    lines = ["# 00b — Hallazgos exploratorios sobre chats-updated.xlsx (ronda 2)\n"]

    # ---------- Paso 1: teléfono ----------
    lines.append("## 1. Teléfono: ¿el re-export arregló el truncamiento?\n")
    muestra_raw = df["id_channel"].dropna().astype(str).head(10).tolist()
    lines.append(f"- Muestra cruda de `id_channel` (10 valores): `{muestra_raw}`\n")

    df["telefono"] = parsear_telefono(df["id_channel"])
    df["pais"] = df["telefono"].map(pais)

    tel_unicos = df["telefono"].dropna().nunique()
    lines.append(f"- Teléfonos únicos en chats-updated.xlsx: **{tel_unicos:,}**")
    lines.append("  (vs. 3.173 \"clientes únicos\" del run anterior sobre chats-junio.csv"
                  " truncado — confirma que el re-export resolvió el problema).")
    longitudes = df["telefono"].dropna().astype(str).str.len().value_counts().sort_index()
    lines.append(f"- Distribución de longitud de teléfono: {longitudes.to_dict()}")
    lines.append("")

    # ---------- Conversaciones a nivel texto (para pasos 2 y 3) ----------
    msgs_cliente = df[(df["direccion"] == 1) & (df["type"] == "text")].sort_values("msg_date") \
        if "msg_date" in df.columns else df[(df["direccion"] == 1) & (df["type"] == "text")]
    texto_cliente = (
        msgs_cliente.groupby("conversation_id")["text"]
        .apply(lambda s: " ".join(s.dropna().astype(str)))
    )
    primeros_msgs_cliente = (
        msgs_cliente.groupby("conversation_id")["text"]
        .apply(lambda s: " ".join(s.dropna().astype(str).head(3)))
    )
    msgs_agente = df[(df["direccion"] == 0) & (df["type"] == "text")]
    texto_agente_full = (
        msgs_agente.groupby("conversation_id")["text"]
        .apply(lambda s: " ".join(s.dropna().astype(str)))
    )
    # texto de agente EXCLUYENDO mensajes que son fichas de producto (para señal 1)
    msgs_agente_no_ficha = msgs_agente[~msgs_agente["text"].fillna("").str.contains(PRODUCTO_FICHA_RE)]
    texto_agente_no_ficha = (
        msgs_agente_no_ficha.groupby("conversation_id")["text"]
        .apply(lambda s: " ".join(s.dropna().astype(str)))
    )
    conv_pais = df.groupby("conversation_id")["pais"].first()
    conv_tel = df.groupby("conversation_id")["telefono"].first()

    conv = pd.DataFrame({
        "pais": conv_pais, "telefono": conv_tel,
        "texto_cliente": texto_cliente,
        "primeros_msgs_cliente": primeros_msgs_cliente,
        "texto_agente": texto_agente_full,
        "texto_agente_no_ficha": texto_agente_no_ficha,
    }).fillna("")

    # ---------- Paso 2: señales de compra confirmada (ronda 2, ajustadas) ----------
    lines.append("## 2. Señales de \"compra confirmada\" — ronda 2 (ajustadas)\n")

    conv["match_pedido_ctx"] = conv["texto_agente_no_ficha"].str.contains(PEDIDO_CONTEXTO_RE) | \
        conv["texto_cliente"].str.contains(PEDIDO_CONTEXTO_RE)
    conv["match_confirmacion_cliente"] = conv["primeros_msgs_cliente"].str.contains(COMPRA_CLIENTE_RE)
    conv["match_pago_agente"] = (
        conv["texto_agente"].str.contains(PAGO_AGENTE_RE)
        | conv["texto_agente"].str.contains(CHECKOUT_URL_RE)
    )
    conv["conversion"] = conv["match_pedido_ctx"] | conv["match_confirmacion_cliente"] | conv["match_pago_agente"]

    n = len(conv)
    for col, label in [
        ("match_pedido_ctx", "(1) pedido/pago confirmado por agente o cliente, con contexto"),
        ("match_confirmacion_cliente", "(2) cliente confirma compra/pago/transferencia (primeros mensajes)"),
        ("match_pago_agente", "(3) agente instruye pago real (cuenta/checkout/frase ancla)"),
        ("conversion", "TOTAL combinado (OR de las 3, definición de \"conversión\")"),
    ]:
        c = int(conv[col].sum())
        lines.append(f"- {label}: **{c:,}** conversaciones ({c/n*100:.2f}%)")
    lines.append("")

    for col, titulo in [
        ("match_pedido_ctx", "(1) pedido/pago confirmado"),
        ("match_confirmacion_cliente", "(2) confirmación del cliente"),
        ("match_pago_agente", "(3) agente instruye pago"),
    ]:
        lines.append(f"### Ejemplos — {titulo}\n")
        nc = int(conv[col].sum())
        if nc:
            ejemplos = conv[conv[col]].sample(min(15, nc), random_state=1)
            for idx, row in ejemplos.iterrows():
                fuente = "cliente" if col == "match_confirmacion_cliente" else "agente"
                texto_col = "primeros_msgs_cliente" if col == "match_confirmacion_cliente" else "texto_agente"
                frag = row[texto_col][:200].replace("\n", " ")
                lines.append(f"- conv `{idx}` ({row['pais']}) — {fuente}: \"{frag}...\"")
        else:
            lines.append("(sin matches)")
        lines.append("")

    # ---------- Paso 3: prefijos dentro de "Otros" ----------
    lines.append("## 3. Prefijos telefónicos dentro de \"Otros\"\n")
    otros = conv[conv["pais"] == "Otros"].copy()
    otros["prefijo2"] = otros["telefono"].map(prefijo_candidato)
    top_prefijos = otros["prefijo2"].value_counts().head(15)
    lines.append(f"- Conversaciones en \"Otros\": **{len(otros):,}** de {n:,} totales "
                 f"({len(otros)/n*100:.2f}%)\n")
    lines.append("| Prefijo | Conversaciones | País probable | Muestra de teléfonos completos |")
    lines.append("|---|---|---|---|")
    for pref, cnt in top_prefijos.items():
        pais_probable = PREFIJOS_CANDIDATOS.get(pref, "?")
        muestra_tel = otros.loc[otros["prefijo2"] == pref, "telefono"].drop_duplicates().head(5).tolist()
        lines.append(f"| {pref} | {cnt:,} | {pais_probable} | {muestra_tel} |")
    lines.append("")

    # ---------- Paso 4: nulos ----------
    lines += seccion_nulos(df, len(df))

    out_path = OUT_DIR / "00b_hallazgos.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"-> {out_path}  ({time.time()-t0:.0f}s total)")


if __name__ == "__main__":
    main()
