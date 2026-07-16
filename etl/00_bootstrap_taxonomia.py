"""
00_bootstrap_taxonomia.py
Se corre UNA sola vez (o cada vez que la cobertura de clasificación sea mala).
No clasifica nada: solo saca una MUESTRA chica y representativa de mensajes
de cliente para que un LLM (o vos a mano) proponga las reglas de la taxonomía.

Esto es lo único del flujo donde "conviene" usar un LLM sobre texto real,
pero acotado a ~300-500 mensajes, no al dataset completo.

Uso:
    python 00_bootstrap_taxonomia.py data/01_raw.parquet
"""
import sys
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)

N_POR_PAIS = 100  # ajustar según cuánta variedad quieras ver


def main(raw_path: str):
    df = pd.read_parquet(raw_path)
    clientes = df[(df["direccion"] == 1) & (df["type"] == "text")].copy()

    # si ya corriste 02_transform.py y tenés columna "pais", usala acá para
    # estratificar la muestra; si no, tomamos una muestra simple
    if "pais" in clientes.columns:
        muestra = (
            clientes.groupby("pais", group_keys=False)
            .apply(lambda g: g.sample(min(len(g), N_POR_PAIS), random_state=42))
        )
    else:
        muestra = clientes.sample(min(len(clientes), N_POR_PAIS * 4), random_state=42)

    textos = (
        muestra["text"]
        .dropna()
        .drop_duplicates()
        .tolist()
    )

    out_path = OUT / "muestra_para_taxonomia.json"
    out_path.write_text(json.dumps(textos, ensure_ascii=False, indent=2))
    print(f"{len(textos)} mensajes únicos de muestra -> {out_path}")
    print(
        "\nSiguiente paso: pegá este JSON (es chico) en el chat y pedile al modelo\n"
        "que te proponga config/taxonomias.yaml con las categorías de intención,\n"
        "fase del journey, fuente de tráfico y fricciones, como listas de regex.\n"
        "Esa taxonomía queda fija y la corre 03_classify.py sobre TODO el dataset,\n"
        "sin volver a tocar un LLM."
    )


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data" / "01_raw.parquet"))
