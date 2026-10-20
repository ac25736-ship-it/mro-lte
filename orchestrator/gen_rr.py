#!/usr/bin/env python3
"""Genera rr.conf a partir de una plantilla con los parámetros A3 expresados en dB.

srsENB copia a3_offset/hysteresis del rr.conf directamente al IE de 36.331, cuyas unidades son 0,5 dB
(srsUE: rrc_meas.cc, Off = 0.5*a3_offset, hyst = 0.5*hysteresis). Aquí se convierte dB -> 2*dB.

Uso: gen_rr.py PLANTILLA SALIDA --offset-db 3 --hys-db 0 --ttt-ms 480
"""
import argparse
from pathlib import Path
from string import Template

TTT_VALIDOS = {0, 40, 64, 80, 100, 128, 160, 256, 320, 480, 512, 640, 1024, 1280, 2560, 5120}


def render(template: Path, offset_db: float, hys_db: float, ttt_ms: int) -> str:
    half_off, half_hys = offset_db * 2, hys_db * 2
    if half_off != int(half_off) or not -30 <= half_off <= 30:
        raise ValueError(f"a3_offset {offset_db} dB fuera de rango/paso 0,5 dB")
    if half_hys != int(half_hys) or not 0 <= half_hys <= 30:
        raise ValueError(f"hysteresis {hys_db} dB fuera de rango/paso 0,5 dB")
    if ttt_ms not in TTT_VALIDOS:
        raise ValueError(f"TTT {ttt_ms} ms no es un valor de 36.331")
    return Template(template.read_text()).substitute(
        A3_OFFSET_HALF_DB=int(half_off), A3_OFFSET_DB=offset_db,
        HYS_HALF_DB=int(half_hys), HYS_DB=hys_db, TTT_MS=ttt_ms)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("template", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--offset-db", type=float, required=True)
    ap.add_argument("--hys-db", type=float, required=True)
    ap.add_argument("--ttt-ms", type=int, required=True)
    a = ap.parse_args()
    a.out.write_text(render(a.template, a.offset_db, a.hys_db, a.ttt_ms))


if __name__ == "__main__":
    main()
