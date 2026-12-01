"""Repite el entrenamiento, la inferencia en navegador y el informe en orden."""

import subprocess
import sys
from pathlib import Path


if __name__ == "__main__":
    raiz = Path(__file__).resolve().parents[1]
    for modulo in ("segmentar", "medir", "evaluar", "informar"):
        subprocess.run([sys.executable, "-m", f"entrenamiento.{modulo}"], cwd=raiz, check=True)
