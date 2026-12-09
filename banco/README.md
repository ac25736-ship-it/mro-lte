# Banco de pruebas: configuración

Banco LTE emulado por software: srsRAN 4G (srsENB + srsUE) por ZeroMQ, un broker de GNU Radio
que mezcla las dos celdas con ganancias controladas por XML-RPC y el núcleo (srsEPC u Open5GS).
**Nada sale al aire.** Con el USRP B200 solo se trabajó por cable con 30–40 dB de atenuación.

| Carpeta / archivo | Qué es | Dónde va instalado |
|---|---|---|
| `srsran/enb.conf`, `ue.conf`, `epc.conf`, `sib.conf`, `rb.conf` | Configuración de srsENB, srsUE y srsEPC (ZMQ, 3350 EARFCN, PLMN 001/01, TAC 7) | `~/.config/srsran/` |
| `srsran/rr.conf` | Celdas del modo **intra-eNB** (dos celdas en un srsENB, A3 en `meas_report_desc`) | `~/.config/srsran/` (el orquestador lo reescribe) |
| `srsran/rr_template.conf`, `rr_template_ra1.conf` | Plantillas que el orquestador rellena con A3 / histéresis / TTT de cada escenario | se leen desde el repo |
| `srsran/rr_enb1.conf`, `rr_enb2.conf` | Celdas del modo **S1** (dos srsENB, 0x19B y 0x19C, cada uno con la otra como vecina). Las genera el orquestador; se dejan como referencia | `~/.config/srsran/` |
| `srsran/user_db.csv` | Base de abonados de srsEPC | `~/.config/srsran/` |
| `open5gs/mme.yaml` | MME de Open5GS (S1AP en 127.0.0.2, PLMN 001/01, TAC 7) | `/etc/open5gs/mme.yaml` |
| `gnuradio/handover_broker.grc` | Flowgraph del broker (GNU Radio 3.10.1.1) | — |
| `gnuradio/intra_enb.py` | El mismo flowgraph compilado con `grcc`; es lo que lanza el orquestador | se lee desde el repo |
| `sistema/g11-ue-carga` | Carga controlada del srsUE (SCHED_OTHER + cgroup v2 `cpu.max`) | `/usr/local/sbin/g11-ue-carga` (root, 755) |
| `sistema/g11-demo.service` | Servicio de usuario systemd de la web | `~/.config/systemd/user/` |

## Valores de laboratorio (no son secretos)

Las credenciales de la SIM simulada son **las de ejemplo que trae srsRAN** y solo sirven en la red de prueba
PLMN 001/01 (MCC 001 = red de test de la UIT):

| Campo | Valor | Archivo |
|---|---|---|
| IMSI | 001010123456780 / 001010123456789 | `ue.conf`, `user_db.csv` |
| K | 00112233445566778899aabbccddeeff | `ue.conf`, `user_db.csv` |
| OPc | 63BFA50EE6523365FF14C1F45F88737D | `ue.conf`, `user_db.csv` |
| IMEI | 353490069873319 | `ue.conf` |

Todas las direcciones IP son de loopback (127.0.0.x) o de la red interna del UE (172.16.0.0/24).
El abonado con estos valores se da de alta en Open5GS con su WebUI o con `open5gs-dbctl`
(ver [`docs/manual_instalacion.md`](../docs/manual_instalacion.md)).

## Puertos ZMQ (los mismos en intra y S1)

```
srsENB celda 1  tx tcp://*:2101  rx tcp://localhost:2100
srsENB celda 2  tx tcp://*:2201  rx tcp://localhost:2200
srsUE           tx tcp://*:2001  rx tcp://localhost:2000
broker          XML-RPC http://localhost:8080  (variables de ganancia de cada celda)
```
