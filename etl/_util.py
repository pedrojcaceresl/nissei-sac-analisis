"""
_util.py — helper compartido, NO es un paso del pipeline.
Da mensajes de error entendibles cuando falta un archivo que debería haber
dejado el paso anterior, en vez de un traceback de Python.
"""
import sys
from pathlib import Path


def requerir_archivo(path: Path, si_falta: str):
    if not path.exists():
        print(f"\n❌ No encontré: {path}\n\n{si_falta}\n", file=sys.stderr)
        sys.exit(1)
