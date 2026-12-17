#!/usr/bin/env python3
"""Verifica las matrices de salida y resume la medición de ciclos."""
import json
from pathlib import Path
from statistics import median
import struct
import sys

from matrices import N, RUNS, referencia

MAGIC = 0x4D41544D554C3031


def analizar(folder):
    sesion = json.loads((folder / "sesion.json").read_text())
    raw = (folder / "mailbox.bin").read_bytes()
    if len(raw) != 96 + 16 * RUNS:
        raise ValueError(f"Buzón incompleto: {len(raw)} bytes")
    (magic, nonce, mode, status, csr_i, csr_d, runs, mepc, mcause, mtval,
     flags, _) = struct.unpack_from("<QQQq8Q", raw)
    if status == -2:
        raise ValueError(f"TRAP: mepc={mepc:#x} mcause={mcause:#x} mtval={mtval:#x}")
    if (magic, nonce, mode, status, runs, csr_i, csr_d) != (
        MAGIC, sesion["nonce"], sesion["modo"], 1, RUNS, 1, mode >> 1
    ):
        raise ValueError(f"Buzón inesperado: estado={status} modo={mode} corridas={runs} CSR={csr_i}/{csr_d}")

    expected = referencia()
    actual = (folder / "resultados_fp32.bin").read_bytes()
    if len(actual) != RUNS * len(expected):
        raise ValueError(f"Matrices incompletas: {len(actual)} bytes")
    if flags:
        raise ValueError(f"Se esperaban operaciones exactas. fflags={flags:#x}")

    cycles, misses = [], []
    for run, (elapsed, d_misses) in enumerate(struct.iter_unpack("<QQ", raw[96:])):
        if not elapsed:
            raise ValueError(f"Falta la medición de la ejecución {run+1}")
        cycles.append(elapsed)
        misses.append(d_misses)
        block = actual[run*len(expected):(run+1)*len(expected)]
        if block != expected:
            for index, (got, want) in enumerate(
                zip(struct.iter_unpack("<I", block), struct.iter_unpack("<I", expected))
            ):
                if got != want:
                    i, j = divmod(index, N)
                    raise ValueError(f"Ejecución {run+1}, C[{i},{j}]: esperado={want[0]:#010x} leído={got[0]:#010x}")

    return {
        "resultado": "PASS_MATMUL",
        "modo": mode,
        "csr_i": csr_i,
        "csr_d": csr_d,
        "lado_matriz": N,
        "fma_por_ejecucion": N**3,
        "elementos_verificados": runs * N**2,
        "ciclos_todas_las_ejecuciones": cycles,
        "ciclos_primera": cycles[0],
        "ciclos_mediana_restantes": median(cycles[1:]),
        "misses_d_todas_las_ejecuciones": misses,
        "fflags": flags,
    }


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    try:
        result = analizar(folder)
    except (OSError, ValueError, KeyError, struct.error) as error:
        result = {"resultado": "FALLO_O_INCOMPLETO", "detalle": str(error)}
    with (folder / "resultado.json").open("x") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
        file.write("\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    sys.exit(result["resultado"] != "PASS_MATMUL")
