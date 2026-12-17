#!/usr/bin/env python3
"""Comprueba el buzón y las palabras de DDR releídas por XSDB."""
import json
from pathlib import Path
import struct
import sys

DATA = 0x80100000
SIZE = 65536
MASK = (1 << 64) - 1
MAGIC = 0x4443414348453031
PATTERN = 0x55AA55AA55AA55AA


def analizar(folder):
    sesion = json.loads((folder / "sesion.json").read_text())
    raw = (folder / "mailbox.bin").read_bytes()
    if len(raw) != 128:
        raise ValueError(f"Buzón incompleto: {len(raw)} bytes")

    (magic, nonce, mode, status, phase, location, expected, actual, csr_i, csr_d,
     cold_cycles, cold_misses, warm_cycles, warm_misses, write_cycles,
     checksum) = struct.unpack("<QQQq12Q", raw)
    if status == -2:
        raise ValueError(f"TRAP fase={phase} mepc={location:#x} mcause={expected:#x} mtval={actual:#x}")
    if (magic, nonce, mode) != (MAGIC, sesion["nonce"], sesion["modo"]):
        raise ValueError("El buzón no coincide con la sesión")
    if status == -1:
        raise ValueError(f"Fallo funcional fase={phase} dirección o CSR={location:#x} "
                         f"esperado={expected:#x} leído={actual:#x}")
    if (status, phase, csr_i, csr_d) != (1, 6, 1, mode >> 1):
        raise ValueError(f"Resultado incompleto: estado={status} fase={phase} CSR I/D={csr_i}/{csr_d}")

    seed = PATTERN ^ nonce
    if checksum != sum(address ^ seed for address in range(DATA, DATA + 4096, 8)) & MASK:
        raise ValueError("El checksum de las cargas difiere del calculado en el PS")
    if min(cold_cycles, warm_cycles, write_cycles) == 0:
        raise ValueError("Medición de ciclos incompleta")

    ddr = (folder / "datos_finales.bin").read_bytes()
    if len(ddr) != SIZE:
        raise ValueError(f"Relectura de DDR incompleta: {len(ddr)} bytes")
    for index, (actual,) in enumerate(struct.iter_unpack("<Q", ddr)):
        address = DATA + 8 * index
        expected = MASK ^ address ^ seed
        if index < 8:
            expected ^= 0xFF << (8 * index)
        if actual != expected:
            raise ValueError(f"DDR difiere en {address:#x}, esperado={expected:#018x}, leído={actual:#018x}")

    return {
        "resultado": "PASS_DDR",
        "modo": mode,
        "csr_i": csr_i,
        "csr_d": csr_d,
        "ciclos_lectura_frio_4KiB": cold_cycles,
        "ciclos_lectura_128_pasadas_4KiB": warm_cycles,
        "ciclos_escritura_64KiB_con_fence": write_cycles,
        "misses_d_frio": cold_misses,
        "misses_d_128_pasadas": warm_misses,
        "bytes_releidos_por_ps": SIZE,
        "carriles_de_byte_verificados": 8,
    }


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    try:
        result = analizar(folder)
        code = 0
    except (OSError, ValueError, KeyError) as exc:
        result = {"resultado": "FALLO_O_INCOMPLETO", "detalle": str(exc)}
        code = 1
    with (folder / "resultado.json").open("x") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
        file.write("\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    sys.exit(code)
