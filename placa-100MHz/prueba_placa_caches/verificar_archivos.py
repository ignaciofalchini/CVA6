"""Verifica el paquete publicado y los archivos de la prueba sin conectar JTAG."""
import hashlib
from pathlib import Path

def verify():
    base = Path(__file__).resolve().parent
    for folder in (base.parent / "paquete_ddr_100mhz", base):
        for line in (folder / "SHA256SUMS.txt").read_text().splitlines():
            digest, name = line.split(None, 1)
            path = folder / name
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Hash distinto: {path}")
    print("PASS: paquete y prueba íntegros. No valida hardware.")

if __name__ == "__main__":
    verify()
