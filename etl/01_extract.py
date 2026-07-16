"""
01_extract.py — solo carga y valida. No clasifica, no agrega nada.
Uso: python 01_extract.py ruta.csv   (o ruta.xlsx)
Salida: data/01_raw.parquet

Nota: id_channel se fuerza a "string" en ambos formatos. En xlsx la fuente ya
es un int64 exacto (sin notación científica), así que castear a string ahí
no pierde precisión — a diferencia del CSV viejo, donde Excel ya lo había
truncado antes de que pandas lo lea (ver out/exploracion/00b_hallazgos.md).
"""
import sys
from pathlib import Path
import pandas as pd
from _util import requerir_archivo

ROOT = Path(__file__).resolve().parent.parent  # etl/ vive un nivel bajo la raíz del repo
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

DTYPES = {
    "msg_id": "int64", "msg_source": "category", "msg_channel": "category",
    "id_channel": "string", "direccion": "int8", "note": "int8",
    "template": "int8", "automatic": "int8", "type": "category",
    "text": "string", "conversation_id": "int64", "nps": "float32",
    "conversation_category": "category", "conversation_state": "category",
    "user_nombre": "category", "user_mail": "category",
}
DATE_COLS = ["msg_date", "conversacion_date", "conversacion_date_taken",
             "conversacion_date_first_answer"]


def main(path_str: str):
    path = Path(path_str)
    requerir_archivo(path, f"Verificá la ruta — se esperaba un archivo .xlsx o .csv de conversaciones en '{path_str}'.")
    if path.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=DTYPES, parse_dates=DATE_COLS, engine="openpyxl")
    else:
        df = pd.read_csv(path, sep=";", dtype=DTYPES, parse_dates=DATE_COLS,
                          dayfirst=True, low_memory=False, encoding="utf-8-sig")
    df = df.rename(columns={"msg_id": "_id"})

    print(f"{len(df):,} filas cargadas\n")
    print("Valores únicos en columnas clave (revisar antes de clasificar):")
    for col in ["msg_source", "msg_channel", "type", "conversation_category",
                "conversation_state"]:
        vals = df[col].dropna().unique().tolist()
        print(f"  {col}: {vals[:15]}{' ...' if len(vals) > 15 else ''}")

    out = DATA / "01_raw.parquet"
    df.to_parquet(out)
    print(f"\n-> {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("\nUso: python 01_extract.py ruta/a/tu_archivo.xlsx  (o .csv)\n", file=sys.stderr)
        sys.exit(1)
    main(sys.argv[1])
