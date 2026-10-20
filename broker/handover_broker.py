#!/usr/bin/env python3
"""Broker ZMQ headless (GNU Radio 3.10) para handover con srsRAN 4G.

Basado en el flujo de la nota de aplicación oficial "Intra-eNB & S1 handover", pero sin GUI:
las ganancias por celda se controlan por XML-RPC.

  DL: celda_i (REQ <- tx_port) * g_i  --+--> (+ ruido) --> REP sink -> UE rx_port
  UL: UE (REQ <- tx_port) --+--> * g_i (+ ruido) --> REP sink -> celda_i rx_port

g_i es una ganancia de amplitud (dB/20), la misma en DL y UL (reciprocidad).
Ruido DL opcional (--noise-db, fastnoise): emula la interferencia de vecinas a plena carga; solo DL.

Puertos (tx, rx) por celda: --cells "2101:2100,2201:2200,2301:2300"; UE: tx 2001, rx 2000.

XML-RPC (por defecto 127.0.0.1:8090):
  set_gains_db([g1, g2, ...]) -> True     (todas a la vez)
  set_gain_db(i, g)           -> True     (i base 0)
  get_gains_db()              -> [..]
  set_noise_db(n)             -> True     (potencia de ruido en dB respecto a amplitud 1; None/-inf = apagado)
  set_state([g..], n)         -> True     (ganancias + ruido en una sola llamada)
  get_noise_db()              -> n | None
  stats()                     -> {"n_cells":.., "uptime_s":..}
"""
import argparse
import math
import signal
import sys
import threading
import time
from xmlrpc.server import SimpleXMLRPCServer

from gnuradio import analog, blocks, gr, zeromq

OFF_DB = -200.0


def db2amp(db):
    return 0.0 if db is None or db <= OFF_DB else 10 ** (db / 20.0)


class Broker(gr.top_block):
    def __init__(self, cells, ue_tx, ue_rx, gains_db, noise_db, seed, timeout_ms):
        gr.top_block.__init__(self, "handover_broker", catch_exceptions=True)
        c = gr.sizeof_gr_complex
        self.n = len(cells)
        self._gains_db = list(gains_db)
        self._noise_db = noise_db
        self.t0 = time.time()

        ue_src = zeromq.req_source(c, 1, f"tcp://localhost:{ue_tx}", timeout_ms, False, -1)
        ue_sink = zeromq.rep_sink(c, 1, f"tcp://*:{ue_rx}", timeout_ms, False, -1)
        dl_add = blocks.add_vcc(1)
        # Ruido DL opcional (--noise-db): emula la interferencia de vecinas a plena carga (lo controla
        # play_trajectory.py según la celda servidora real). fastnoise_source_c (tabla precalculada) cuesta ~3 %
        # de un núcleo; noise_source_c exacto costaba ~19 % por instancia. Solo DL (el UL queda sin interferencia).
        self.with_noise = noise_db is not None
        self.noise_dl = None

        self.mul_dl, self.mul_ul = [], []
        for i, (tx, rx) in enumerate(cells):
            src = zeromq.req_source(c, 1, f"tcp://localhost:{tx}", timeout_ms, False, -1)
            sink = zeromq.rep_sink(c, 1, f"tcp://*:{rx}", timeout_ms, False, -1)
            g = db2amp(gains_db[i])
            mdl = blocks.multiply_const_cc(g)
            mul = blocks.multiply_const_cc(g)
            self.connect(src, mdl, (dl_add, i))
            self.connect(ue_src, mul, sink)
            self.mul_dl.append(mdl)
            self.mul_ul.append(mul)
        if self.with_noise:
            # amplitud fija 1 y nivel con multiply_const: fastnoise.set_amplitude() regenera la tabla (~137 ms)
            self.noise_src = analog.fastnoise_source_c(analog.GR_GAUSSIAN, 1.0, seed, 2 ** 22)
            self.noise_dl = blocks.multiply_const_cc(db2amp(noise_db))
            dl_noise_add = blocks.add_vcc(1)
            self.connect(dl_add, (dl_noise_add, 0))
            self.connect(self.noise_src, self.noise_dl, (dl_noise_add, 1))
            self.connect(dl_noise_add, ue_sink)
        else:
            self.connect(dl_add, ue_sink)

    # --- API XML-RPC ---
    def set_gains_db(self, gains):
        if len(gains) != self.n:
            raise ValueError(f"se esperaban {self.n} ganancias")
        for i, g in enumerate(gains):
            self._set(i, float(g))
        return True

    def set_gain_db(self, i, g):
        self._set(int(i), float(g))
        return True

    def _set(self, i, g):
        a = db2amp(g)
        self.mul_dl[i].set_k(a)
        self.mul_ul[i].set_k(a)
        self._gains_db[i] = g

    def get_gains_db(self):
        return list(self._gains_db)

    def set_noise_db(self, n):
        if not self.with_noise:
            raise RuntimeError("broker iniciado sin --noise-db: el ruido no está instanciado")
        n = None if n is None or (isinstance(n, float) and math.isinf(n)) else float(n)
        self.noise_dl.set_k(db2amp(n))
        self._noise_db = n
        return True

    def get_noise_db(self):
        return self._noise_db

    def set_state(self, gains, noise_db=None):
        """Ganancias y (si hay ruido) nivel de ruido en una sola llamada."""
        self.set_gains_db(gains)
        if noise_db is not None and self.with_noise:
            self.set_noise_db(noise_db)
        return True

    def stats(self):
        return {"n_cells": self.n, "uptime_s": time.time() - self.t0}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cells", default="2101:2100,2201:2200", help="tx:rx por celda, separados por coma")
    ap.add_argument("--ue", default="2001:2000", help="tx:rx del UE")
    ap.add_argument("--gains-db", default=None, help="ganancias iniciales, p. ej. '0,-20'")
    ap.add_argument("--noise-db", type=float, default=None, help="potencia de ruido inicial en dB (omitir = sin ruido)")
    ap.add_argument("--seed", type=int, default=1, help="semilla de los generadores de ruido")
    ap.add_argument("--xmlrpc", default="127.0.0.1:8090")
    ap.add_argument("--timeout-ms", type=int, default=100)
    a = ap.parse_args()

    cells = [tuple(int(p) for p in c.split(":")) for c in a.cells.split(",")]
    ue_tx, ue_rx = (int(p) for p in a.ue.split(":"))
    gains = [float(g) for g in a.gains_db.split(",")] if a.gains_db else [0.0] + [-20.0] * (len(cells) - 1)
    if len(gains) != len(cells):
        sys.exit("--gains-db debe tener una ganancia por celda")

    tb = Broker(cells, ue_tx, ue_rx, gains, a.noise_db, a.seed, a.timeout_ms)
    host, port = a.xmlrpc.rsplit(":", 1)
    srv = SimpleXMLRPCServer((host, int(port)), logRequests=False, allow_none=True)
    for f in ("set_gains_db", "set_gain_db", "get_gains_db", "set_noise_db", "get_noise_db", "set_state", "stats"):
        srv.register_function(getattr(tb, f), f)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def stop(*_):
        srv.shutdown()
        tb.stop()
        tb.wait()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    tb.start()
    print(f"broker listo: {len(cells)} celdas {cells}, UE {ue_tx}:{ue_rx}, ganancias {gains} dB, "
          f"ruido {a.noise_db} dB, XML-RPC {a.xmlrpc}", flush=True)
    signal.pause()


if __name__ == "__main__":
    main()
