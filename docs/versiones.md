# Versiones fijadas — Fase 1 (2026-10-19)

| Componente | Versión | Origen |
|---|---|---|
| Ubuntu | 24.04.3 LTS (noble), kernel 7.0.0-30-generic | — |
| GCC | 13.3.0-6ubuntu2~24.04.1 | apt |
| CMake | 3.28.3-1build7 | apt |
| srsRAN 4G | release_23_11, commit `eea87b1d893ae58e0b08bc381730c502024ae71f` | github.com/srsran/srsRAN_4G; build Release, `-DENABLE_WERROR=OFF`, ISA nativa (AVX2) |
| libzmq | 4.3.5-1build2 | apt |
| libmbedtls | 2.28.8-1 | apt |
| libfftw3 | 3.3.10-1ubuntu3 | apt |
| Boost (program_options) | 1.83.0 | apt |
| GNU Radio | 3.10.9.2-1.1ubuntu2 | apt |
| Open5GS | 2.8.0~noble5 | PPA open5gs/latest |
| MongoDB | 7.0.45, imagen `mongo@sha256:c53852c00c23ca9f23fc39690350ffa9a80e3642fe8f96879726d8da0abe80a7` | Docker Hub (`scripts/mongo_docker.sh`) |
| open5gs-dbctl | 0.10.3 (de Open5GS v2.8.0) | `scripts/open5gs-dbctl` |
| Docker | 29.7.2 | ya instalado |
| iperf3 | 3.16-1build2 | apt |
| tshark | 4.2.2-1.1build3 | apt |
| Python | 3.12.3 | sistema (broker GNU Radio) |
| Python ML (.venv) | ver `requirements.lock` | pip |

Notas:
- La ISA nativa (`AUTO_DETECT_ISA`, valor por defecto) hace que el binario sea específico de esta CPU. En otra laptop hay que recompilar con `scripts/build_srsran.sh`.
- El paquete `mongodb-org` 8.0.34 está instalado, pero su servicio quedó deshabilitado (ver bitácora). Solo se usa su `mongosh` como cliente.
