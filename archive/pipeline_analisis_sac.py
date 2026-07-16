"""
Pipeline de análisis SAC Nissei — corre 100% local con pandas.
Objetivo: nunca mandar el CSV crudo a un LLM. Este script lee el CSV,
clasifica cada conversación, y exporta JSONs chicos (agregados) por sección,
que son los únicos que se pegan en el chat.

Uso:
    python pipeline_analisis_sac.py ruta_al_csv.csv

Salida:
    ./out/conversaciones_enriquecidas.parquet   (cache, no se sube al chat)
    ./out/agregados/seccion_XX.json             (esto sí se sube, es chico)
"""

import sys
import json
import re
from pathlib import Path

import pandas as pd
import numpy as np

OUT = Path("out")
OUT.mkdir(exist_ok=True)
(OUT / "agregados").mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# 1. CARGA — dtypes explícitos para no reventar memoria con un CSV de varios MB
# ---------------------------------------------------------------------------
def cargar_csv(path: str) -> pd.DataFrame:
    dtypes = {
        "_id": "int64",
        "msg_source": "category",
        "msg_channel": "category",
        "id_channel": "string",          # NUNCA float: se corrompe el teléfono
        "direccion": "int8",
        "note": "int8",
        "template": "int8",
        "automatic": "int8",
        "type": "category",
        "text": "string",
        "conversation_id": "int64",
        "nps": "float32",
        "conversation_category": "category",
        "conversation_state": "category",
        "user_nombre": "category",
        "user_mail": "category",
    }
    date_cols = [
        "msg_date", "conversacion_date", "conversacion_date_taken",
        "conversacion_date_first_answer",
    ]
    df = pd.read_csv(
        path, sep="\t", dtype=dtypes, parse_dates=date_cols,
        dayfirst=True, low_memory=False,
    )
    return df


# ---------------------------------------------------------------------------
# 2. LIMPIEZA / DERIVADOS BÁSICOS
# ---------------------------------------------------------------------------
def parsear_telefono(id_channel: pd.Series) -> pd.Series:
    """id_channel llega tipo '5,95981E+11' (Excel corrompió el número).
    Si tu export ya trae el teléfono como string entero, saltate esta función."""
    def fix(v):
        if pd.isna(v):
            return None
        v = str(v).replace(",", ".")
        try:
            return str(int(float(v)))
        except ValueError:
            return re.sub(r"\D", "", v)
    return id_channel.map(fix)


PREFIJOS = {"595": "Paraguay", "55": "Brasil", "54": "Argentina"}


def pais_desde_telefono(tel: str) -> str:
    if not tel:
        return "Otros"
    for pref, pais in PREFIJOS.items():
        if tel.startswith(pref):
            return pais
    return "Otros"


# ---------------------------------------------------------------------------
# 3. TAXONOMÍAS — EDITAR ACÁ, es lo único que requiere tu criterio de negocio
#    (esto reemplaza "pedirle al LLM que lea cada mensaje")
# ---------------------------------------------------------------------------
KEYWORDS_INTENCION = {
    "pide_humano": [r"\bhablar con (un )?agente\b", r"\bpersona real\b", r"\boperador\b"],
    "envio_retiro": [r"\benv[ií]o\b", r"\bretiro\b", r"\bentrega\b", r"\bsucursal\b"],
    "stock": [r"\bstock\b", r"\bdisponib", r"\bhay\s"],
    "pago": [r"\btransferencia\b", r"\btarjeta\b", r"\bcuotas?\b", r"\bpix\b"],
    "precio": [r"\bprecio\b", r"\bcu[aá]nto (cuesta|sale|vale)\b", r"\bcotizaci[oó]n\b"],
    "estado_pedido": [r"\bestado de mi pedido\b", r"\b#?\d{6,}\b"],
    # TODO: completar con el resto de la taxonomía real (color/variante, chip/bandas, etc.)
}

FUENTE_TRAFICO_PATRONES = {
    "nissei.com": r"llego desde nissei\.com",
    "comprasparaguai": r"compras paragua[iy]",
    "ref_portugues": r"gostaria de saber mais sobre o produto",
}

FASE_KEYWORDS = {
    "pre_compra": KEYWORDS_INTENCION["precio"] + KEYWORDS_INTENCION["stock"],
    "en_proceso": KEYWORDS_INTENCION["pago"] + KEYWORDS_INTENCION["envio_retiro"],
    "post_compra": KEYWORDS_INTENCION["estado_pedido"] + [r"\breclamo\b", r"\bcancelar\b"],
}


def clasificar_texto(texto: str, patrones: dict) -> list[str]:
    if not texto:
        return []
    t = texto.lower()
    return [k for k, regs in patrones.items() if any(re.search(r, t) for r in regs)]


# ---------------------------------------------------------------------------
# 4. NIVEL CONVERSACIÓN — acá es donde vive casi todo el análisis
# ---------------------------------------------------------------------------
def construir_conversaciones(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["telefono"] = parsear_telefono(df["id_channel"])
    df["pais"] = df["telefono"].map(pais_desde_telefono)

    msgs_cliente = df[(df["direccion"] == 1) & (df["type"] == "text")]
    texto_por_conv = (
        msgs_cliente.groupby("conversation_id")["text"]
        .apply(lambda s: " ".join(s.dropna()))
    )
    primer_msg_cliente = (
        msgs_cliente.sort_values("msg_date")
        .groupby("conversation_id")["text"].first()
    )

    conv = df.groupby("conversation_id").agg(
        pais=("pais", "first"),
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
        conversacion_date=("conversacion_date", "first"),
    )
    conv["texto_cliente"] = texto_por_conv
    conv["primer_msg_cliente"] = primer_msg_cliente

    conv["intenciones"] = conv["texto_cliente"].map(
        lambda t: clasificar_texto(t, KEYWORDS_INTENCION)
    )
    conv["fase"] = conv["texto_cliente"].map(
        lambda t: clasificar_texto(t, FASE_KEYWORDS)
    )
    conv["fuente"] = conv["primer_msg_cliente"].map(
        lambda t: next(
            (k for k, p in FUENTE_TRAFICO_PATRONES.items()
             if t and re.search(p, t.lower())),
            "sin_referencia_web",
        )
    )
    return conv


# ---------------------------------------------------------------------------
# 5. EXPORT DE AGREGADOS — esto es lo único que se sube al chat
# ---------------------------------------------------------------------------
def exportar_json(nombre: str, data: dict):
    path = OUT / "agregados" / f"{nombre}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    print(f"  -> {path}  ({path.stat().st_size} bytes)")


def seccion_resumen_ejecutivo(conv: pd.DataFrame):
    total = len(conv)
    sin_respuesta = int((conv["time_first_answer"].isna()).sum())
    data = {
        "conversaciones": total,
        "clientes_unicos": int(conv["telefono"].nunique()) if "telefono" in conv else None,
        "abandono_pct": round(100 * sin_respuesta / total, 1),
        "sin_respuesta": sin_respuesta,
        "sla_p50_bruto_min": round(conv["time_first_answer"].median() / 60, 1),
        "nps_promedio": round(conv["nps"].mean(), 1) if conv["nps"].notna().any() else None,
        "por_pais": conv["pais"].value_counts().to_dict(),
    }
    exportar_json("01_resumen_ejecutivo", data)


def seccion_fuentes_trafico(conv: pd.DataFrame):
    data = {
        "por_fuente": conv["fuente"].value_counts().to_dict(),
        "abandono_por_fuente_pct": (
            conv.assign(sin_resp=conv["time_first_answer"].isna())
            .groupby("fuente")["sin_resp"].mean().mul(100).round(1).to_dict()
        ),
    }
    exportar_json("16_fuentes_trafico", data)


# ---------------------------------------------------------------------------
def main():
    if len(sys.argv) < 2:
        print("Uso: python pipeline_analisis_sac.py ruta_al_csv.csv")
        sys.exit(1)

    print("Cargando CSV...")
    df = cargar_csv(sys.argv[1])
    print(f"  {len(df):,} filas de mensajes")

    print("Construyendo tabla de conversaciones (esto se cachea)...")
    conv = construir_conversaciones(df)
    conv.to_parquet(OUT / "conversaciones_enriquecidas.parquet")
    print(f"  {len(conv):,} conversaciones -> out/conversaciones_enriquecidas.parquet")

    print("Exportando agregados por sección (JSON chico, esto sí se sube al chat)...")
    seccion_resumen_ejecutivo(conv)
    seccion_fuentes_trafico(conv)
    # TODO: agregar una función seccion_XX() por cada una de las 21 secciones
    #       del documento "prompt_reconstruido_nissei_sac.md", todas leyendo
    #       del mismo `conv` (o recargando el parquet) — no del CSV crudo.

    print("\nListo. Subí solo los .json de out/agregados/, no el parquet ni el CSV.")


if __name__ == "__main__":
    main()
