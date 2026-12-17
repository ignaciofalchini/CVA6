"""Genera las entradas FP32 y la referencia de producto en enteros exactos."""
from pathlib import Path
import struct

N = 64
RUNS = 6


def entradas():
    a = [[(3*i + 5*k + i*k % 7 + 1) % 19 - 9 for k in range(N)] for i in range(N)]
    b = [[(7*k + 2*j + (k ^ j) % 11) % 17 - 8 for j in range(N)] for k in range(N)]
    return a, b


def fp32(matrix):
    return b"".join(struct.pack("<f", value) for row in matrix for value in row)


def referencia():
    a, b = entradas()
    columns = tuple(zip(*b))
    return fp32([[sum(x*y for x, y in zip(row, col)) for col in columns] for row in a])


if __name__ == "__main__":
    Path("entradas.bin").write_bytes(b"".join(map(fp32, entradas())))
