#!/usr/bin/env python3
"""Compara bits y fflags de los casos de FPU capturados desde DDR."""
import json
from pathlib import Path
import struct
import sys

MAGIC = 0x4650555445535431


def analizar(folder):
    session = json.loads((folder / "sesion.json").read_text())
    raw = (folder / "mailbox.bin").read_bytes()
    if len(raw) != 512:
        raise ValueError(f"Buzón incompleto: {len(raw)} bytes")
    magic, nonce, status, count, mepc, cause, tval = struct.unpack_from("<QQq4Q", raw)
    if status == -2:
        return {"resultado": "TRAP", "mepc": hex(mepc), "mcause": hex(cause), "mtval": hex(tval)}
    cases = json.loads(Path(__file__).with_name("casos.json").read_text())
    if (magic, nonce, status, count) != (MAGIC, session["nonce"], 1, len(cases)):
        raise ValueError(f"Buzón inesperado: estado={status}, casos={count}, nonce={nonce}")
    rows = []
    for index, case in enumerate(cases):
        bits, flags = struct.unpack_from("<QQ", raw, 64 + 16 * index)
        ok = (bits, flags) == (int(case["bits"], 16), case["fflags"])
        rows.append({
            "id": index + 1,
            "caso": case["caso"],
            "bits_esperados": case["bits"],
            "bits_leidos": hex(bits),
            "fflags_esperados": case["fflags"],
            "fflags_leidos": flags,
            "ok": ok,
        })
    failed = [row["id"] for row in rows if not row["ok"]]
    return {
        "resultado": "FAIL_FPU" if failed else "PASS_FPU",
        "casos_probados": len(rows),
        "casos_correctos": len(rows) - len(failed),
        "casos_fallidos": failed,
        "casos": rows,
    }


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    try:
        result = analizar(folder)
    except (OSError, ValueError, KeyError, struct.error) as error:
        result = {"resultado": "INCOMPLETO", "detalle": str(error)}
    with (folder / "resultado.json").open("x") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
        file.write("\n")
    print(json.dumps({key: value for key, value in result.items() if key != "casos"}, ensure_ascii=False))
    for case in result.get("casos", []):
        if not case["ok"]:
            print(json.dumps(case, ensure_ascii=False))
    sys.exit(result["resultado"] != "PASS_FPU")
