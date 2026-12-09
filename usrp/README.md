# Validación con radio real: USRP B200 (laboratorio FIEE, 09/11/2026)

Objetivo: comprobar con hardware que lo que el banco emula por software es físico. Se verificó que una ganancia
del broker equivale a dB reales y que srsENB genera una portadora LTE de 5 MHz correcta.
**Todo fue por cable con atenuadores (≥ 39 dB nominales); nada se transmitió al aire.**

Equipos: Ettus **USRP B200** del laboratorio (rev 5, FPGA 16.0, USB 3), analizador **R&S FSH4**, atenuadores
HAMEG HZ24 (3 + 6 + 10 + 20 dB, BNC). Software: UHD 4.1.0.5, GNU Radio 3.10.1.1, srsRAN 4G compilado con los
plugins `libsrsran_rf_uhd.so` y `libsrsran_rf_zmq.so`, en Ubuntu 22.04 nativo.

## Archivos (salidas de consola sin editar)

| Carpeta | Contenido |
|---|---|
| `0_entorno/entorno.txt` | Versiones de UHD y GNU Radio, binarios de srsRAN, gcc |
| `1_probe/` | `uhd_find_devices` y `uhd_usrp_probe` (B200 detectado por USB 3, register loopback test passed) |
| `2_benchmark/` | `benchmark_rate` solo RX a 7,68 / 20 / 40 MS/s |
| `3_uhd_fft/uhd_fft_A.log` | Consola de `uhd_fft` (el espectro a 2,41 GHz se comparó con el FSH4) |
| `scripts/portal_shot.py` | Captura de pantalla por xdg-desktop-portal (Wayland), usada para documentar la sesión |

Las fotos del montaje y las capturas del FSH4 no están en este repositorio (no se encontraron en la máquina del banco).

## Resultados

**Rendimiento USB** (`benchmark_rate`, solo RX):

| Tasa | Duración | Muestras recibidas | Pérdidas / overruns |
|---|---|---|---|
| 7,68 MS/s (LTE 5 MHz) | 30 s | 230 791 560 | 0 |
| 20 MS/s | 30 s | 601 015 929 | 0 |
| 40 MS/s | 15 s | 602 013 991 | 0 |

**Tono conducido a 915 MHz** (B200 TX/RX → 39 dB → FSH4), `tx_waveforms` variando la ganancia:

| Ganancia TX (dB) | 40 | 50 | 60 | 70 | 80 |
|---|---|---|---|---|---|
| FSH4 (dBm) | −77,8 | −67,7 | −57,6 | −47,5 | −37,8 |

Pendiente **1,00 dB/dB** en 40 dB de rango, con compresión leve en 80. Esto valida el supuesto del broker
(margen = 20·log₁₀(g₂/g₁)). Desvío de frecuencia entre B200 y FSH4: 3,5 ppm.

**Portadora LTE de srsENB** (25 PRB, DL 2680 MHz, por cable, Open5GS activo):

```bash
sudo srsenb --enb_files.rr_config=$HOME/.config/srsran/rr_enb1.conf --enb.enb_id=0x19B --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --rf.device_name=uhd --rf.device_args="type=b200" --rf.tx_gain=80 --rf.rx_gain=30
```

| Magnitud | Simulación (E2, `pdsch_enodeb`) | Radio real (B200 + FSH4) |
|---|---|---|
| Ancho ocupado al 99 % | 4,48 MHz | **4,52 MHz** (teórico 4,50) |
| ACLR | — | ≥ 37,7 dB (limitado por el rango dinámico de la medición) |
| Potencia de canal (5 MHz) | — | −56,6 dBm |

Con un solo USRP no hubo attach por radio, ping ni BLER frente a atenuación. Eso queda como trabajo futuro.
