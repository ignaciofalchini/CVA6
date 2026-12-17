"""Reanaliza la campaña del 27/11 sin conectarse a la placa ni alterar los resultados."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
EVIDENCIA = ROOT / "prueba_placa_caches/evidencia"
PRUEBAS = {
    "icache4": ("prueba_icache_4vias", "icache4"),
    "ddr1g": ("prueba_ddr_1GiB", "barrido"),
    "dcache": ("prueba_dcache", "dcache"),
    "fpu": ("prueba_fpu", "fpu"),
    "matmul": ("benchmark_matmul", "matmul"),
}


def revisar(nombre):
    original = EVIDENCIA / nombre
    categoria = nombre.split("_")[0]
    carpeta, programa = PRUEBAS[categoria]
    suite = ROOT / carpeta
    imagen = (suite / (programa + ".bin")).read_bytes()
    sesion = next(original.glob("sesion.*")).read_text()
    if (imagen != (original / "programa_releido.bin").read_bytes()
            or hashlib.sha256(imagen).hexdigest() not in sesion):
        raise ValueError(f"{nombre} tiene un binario distinto del registrado")
    with TemporaryDirectory() as tmp:
        copia = Path(tmp) / nombre
        shutil.copytree(original, copia, ignore=shutil.ignore_patterns("resultado.*"))
        if categoria == "icache4":
            nonce, modo = re.search(r"nonce=(\d+) modo=([01])", sesion).groups()
            subprocess.run(["tclsh"], cwd=suite, check=True,
                           env=dict(os.environ, KR260_JTAG_SERIAL="OFFLINE", CARPETA=str(copia)),
                           input=f"source jtag.tcl\nicache4::informar $::env(CARPETA) {nonce} {modo}\n",
                           text=True, stdout=subprocess.PIPE)
            salida = "resultado.txt"
            if (copia / salida).read_bytes() != (original / salida).read_bytes():
                raise ValueError(nombre)
            estado = (copia / salida).read_text().splitlines()[0]
            if estado not in ("PASS_ICACHE_4VIAS", "CONTROL_SIN_ICACHE_OK"):
                raise ValueError(estado)
        else:
            subprocess.run([sys.executable, "analizar.py", str(copia)], cwd=suite,
                           check=True, stdout=subprocess.PIPE)
            resultado = json.loads((copia / "resultado.json").read_text())
            if resultado != json.loads((original / "resultado.json").read_text()):
                raise ValueError(nombre)
            estado = resultado["resultado"]
        print(nombre, estado)


if __name__ == "__main__":
    for nombre in ("ddr1g_20261127_r1", "fpu_20261127_r1", "icache4_manual_i_r1",
                   "icache4_20261127_r1_m0", "icache4_20261127_r1_m1",
                   "dcache_20261127_r1_m1", "dcache_20261127_r1_m3",
                   "matmul_20261127_r1_m1", "matmul_20261127_r1_m3"):
        revisar(nombre)
