# Plan nativo — Banco LTE del Grupo 11 en Ubuntu 22.04.5 (v2)

Grupo 11 · Comunicaciones Móviles 2026-II · UNMSM
Para: las **dos** laptops del laboratorio. Las dos quedan **iguales**: cualquiera puede hacer de eNB, de UE o correr Open5GS.

---

## Parte 1 — Para la persona (antes de abrir el asistente)

### 1.1 Laptops

| Laptop | CPU / RAM | Sistema actual | Qué se hace |
|---|---|---|---|
| Alex — HP 5500U | Ryzen 5 5500U · 8 GB | CachyOS | instalar Ubuntu 22.04.5 **al lado** de CachyOS |
| Compañero — HP 15-da0xxx | i7-8550U · 8 GB · 1,5 TB | Ubuntu 26.04 | instalar Ubuntu 22.04.5 **al lado** del 26.04 |

¿Por qué 22.04.5 y no la que ya hay? Es la versión de la VM de Daniel: srsRAN 23.11 compila sin parches, UHD 4.1 viene en los repositorios y MongoDB 8 tiene paquete oficial.

### 1.2 Lo que hay que tener

- USB de 8 GB o más con **Ubuntu 22.04.5 Desktop** (amd64), hecho con Rufus o balenaEtcher. **El mismo USB sirve para las dos laptops.** La ISO pesa ~4,7 GB: bajarla con wifi, no con datos.
- Respaldo de lo importante de cada laptop (se van a tocar particiones).
- De Daniel: `traspaso_nativo.tgz` (scripts, broker y configs) y `GUIA_TRASPASO_G11_handover_ML.md`.
- Este archivo.

### 1.3 Instalar Ubuntu al lado del sistema actual (dual boot)

1. Arrancar desde el USB (en HP: **F9** al encender = menú de arranque) → **"Probar Ubuntu"**.
2. Abrir **GParted** y reducir la partición del sistema actual en **~70 GB** (CachyOS suele ser btrfs, Ubuntu 26.04 ext4: GParted maneja los dos). La partición no puede estar en uso, por eso se hace desde el USB. Aplicar y esperar.
   - Si la laptop tiene dos discos (SSD + HDD), usar el **SSD**.
3. Lanzar el instalador → **"Algo más"** (instalación manual):
   - Espacio libre → nueva partición **ext4**, punto de montaje **`/`**.
   - La partición **EFI** que ya existe (FAT32, ~300 MB–2 GB, marcada `boot, esp`): uso "Partición del sistema EFI", **NO formatear**.
   - Gestor de arranque en el disco donde está esa EFI.
   - **Desmarcar** "Descargar actualizaciones durante la instalación" (ahorra datos).
4. Al terminar, reiniciar. Para elegir el sistema: **F9** al encender. Es normal que el menú de Ubuntu 22.04 no muestre el otro sistema; con F9 siempre se puede elegir.

### 1.4 Abrir el asistente en el Ubuntu 22.04 nuevo

```bash
sudo apt update && sudo apt install -y curl git
# instalar el asistente de código (según su documentación)
mkdir -p ~/g11 && cd ~/g11      # copiar aquí: este plan, la guía y traspaso_nativo.tgz
# abrir el asistente
```
Pedirle: **"Lee PLAN_NATIVO_G11.md y ejecútalo fase por fase en esta laptop."**

### 1.5 Datos (descarga aproximada por laptop, sin contar la ISO)

| Qué | Aprox. | ¿Para el lab? |
|---|---|---|
| Compilación + dependencias de srsRAN | ~300 MB | sí |
| UHD + imágenes solo B2xx | ~100 MB | sí |
| srsRAN 4G (clon superficial) | ~30 MB | sí |
| MongoDB 8 + Open5GS | ~300 MB | sí |
| el asistente | ~200 MB + poco por sesión | sí |
| GNU Radio (banco ZMQ con broker) | ~600 MB | **opcional** (fase 6) |
| pandas / scikit-learn | ~100 MB | **opcional** |

Mínimo para el laboratorio: **~1 GB por laptop**.

---

## Parte 2 — Para el asistente

Eres el asistente en una laptop del Grupo 11. Contexto completo: `GUIA_TRASPASO_G11_handover_ML.md` (lee §4, §6, §7, §8 y §13). Objetivo: reproducir en Ubuntu 22.04.5 nativo lo que vive en la VM de Daniel, para la sesión de USRP en laboratorio. Las dos laptops se configuran igual.

### Reglas

1. **Fase por fase.** Ejecuta, muestra la salida relevante, comprueba el criterio "OK" y recién sigue. Si falla, diagnostica antes de avanzar.
2. **Verifica, no asumas** (versiones, rutas, servicios: `apt policy`, `ls`, `grep`, `systemctl`).
3. **Pide confirmación** antes de: `sudo make install`, añadir repos/PPAs, editar archivos de `/etc`, borrar cualquier cosa.
4. **Ahorra datos:** el usuario puede estar con datos móviles. Nada de descargas que no estén en este plan sin preguntar. Las fases marcadas "opcional" solo si el usuario lo pide.
5. **Regla de oro del USRP:** nunca transmitir al aire. Solo cable SMA con 30–40 dB de atenuación entre TX y RX (el RX aguanta −15 dBm como máximo). No lances nada con `--rf.device_name=uhd` que transmita (`tx_waveforms`, `srsenb`, `srsue`) sin que el usuario confirme que los atenuadores están puestos.
6. Responde en español, corto, con comandos listos y lo que tiene que salir.

### Datos que vienen de la VM

- `traspaso_nativo.tgz`: `sweep/`, `handover_broker.grc`, `intra_enb.py`, `.config/srsran/` (enb.conf, ue.conf, epc.conf, rr.conf, rr_enb1.conf, rr_enb2.conf).
- srsRAN 4G 23.11, commit **`bef8680d5`**, compilado con ZMQ y UHD.
- UHD 4.1.0.5 (repos de 22.04), GNU Radio 3.10 (repos), Open5GS 2.8.x (PPA), MongoDB 8.
- Diff real de `/etc/open5gs/mme.yaml` en la VM:
  - bloques `gummei` y `tai`: `mcc: 999 → 001`, `mnc: 70 → 01`
  - bloque `tai`: `tac: 1 → 7`
  - (los mismos cambios de PLMN en dos bloques comentados, sin efecto)
- Abonado: IMSI `001010123456780`, K `00112233445566778899aabbccddeeff`, OPc `63BFA50EE6523365FF14C1F45F88737D`, APN `internet`.
- Los scripts usan rutas `/home/daniel/...` escritas a mano.

### Fase 1 — Comprobaciones

```bash
lsb_release -a; lscpu | grep -E "Model name|^CPU\(s\)"; free -h; df -h ~
grep -o -m1 avx /proc/cpuinfo
lsusb -t | grep -i xhci
```
OK: Ubuntu 22.04.x, `avx` presente, ≥ 30 GB libres en `~`, existe un bus xHCI a **5000M** (USB 3.0).

### Fase 2 — Dependencias y UHD

```bash
sudo apt update && sudo apt install -y build-essential cmake libfftw3-dev libmbedtls-dev \
  libboost-program-options-dev libconfig++-dev libsctp-dev libzmq3-dev \
  libuhd-dev uhd-host iperf3
sudo uhd_images_downloader -t b2xx
uhd_config_info --version
```
OK: UHD 4.1.x; las imágenes `usrp_b200_fpga.bin` y `usrp_b210_fpga.bin` existen (`ls /usr/share/uhd/images | grep b2`). El NI USRP-2901 usa la imagen del B210.

### Fase 3 — srsRAN 4G desde fuente

```bash
cd ~ && git clone --depth 1 --branch release_23_11 https://github.com/srsran/srsRAN_4G.git
cd srsRAN_4G && git log -1 --format="%h %s"
```
Compara el hash con `bef8680d5`. Si coincide, sigue. Si no coincide, **avisa al usuario** y propone traer ese commit exacto (más descarga) o seguir con la punta de `release_23_11` (es la misma versión 23.11); que decida él.

```bash
mkdir -p build && cd build && cmake ../ 2>&1 | grep -iE "uhd|zeromq|zmq"   # UHD y ZeroMQ deben aparecer encontrados
make -j4                      # -j4: solo hay 8 GB de RAM
sudo make install && sudo ldconfig
sudo srsran_install_configs.sh user
ls /usr/local/lib/libsrsran_rf_*
```
OK: aparecen `libsrsran_rf_uhd.so` y `libsrsran_rf_zmq.so`.

### Fase 4 — MongoDB 8 y Open5GS

```bash
curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc | sudo gpg -o /usr/share/keyrings/mongodb-server-8.0.gpg --dearmor
echo "deb [ arch=amd64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu jammy/mongodb-org/8.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-8.0.list
sudo apt update && sudo apt install -y mongodb-org && sudo systemctl enable --now mongod
sudo add-apt-repository -y ppa:open5gs/latest && sudo apt install -y open5gs
```

Aplicar el diff de `mme.yaml`:
```bash
sudo cp /etc/open5gs/mme.yaml /etc/open5gs/mme.yaml.orig
sudo sed -i 's/mcc: 999/mcc: 001/; s/mnc: 70/mnc: 01/' /etc/open5gs/mme.yaml
grep -n "tac:" /etc/open5gs/mme.yaml
```
Cambia a `tac: 7` **solo** el `tac` del bloque `tai` activo (no comentado); muéstrale al usuario la línea antes de editarla. Luego:
```bash
sudo diff /etc/open5gs/mme.yaml.orig /etc/open5gs/mme.yaml   # debe parecerse al diff de la VM
sudo systemctl restart open5gs-mmed
```

Abonado:
```bash
cd ~ && wget https://raw.githubusercontent.com/open5gs/open5gs/main/misc/db/open5gs-dbctl && chmod +x open5gs-dbctl
./open5gs-dbctl add 001010123456780 00112233445566778899aabbccddeeff 63BFA50EE6523365FF14C1F45F88737D
./open5gs-dbctl showpretty | head -30
systemctl is-active open5gs-mmed open5gs-sgwcd open5gs-sgwud open5gs-smfd open5gs-upfd open5gs-hssd open5gs-pcrfd mongod
```
OK: el abonado aparece y todos los servicios dicen `active`.

### Fase 5 — Archivos del banco y rutas

```bash
cd ~ && tar xzf ~/g11/traspaso_nativo.tgz
grep -rln "/home/daniel" ~/sweep ~/.config/srsran ~/intra_enb.py
[ "$USER" != daniel ] && sudo ln -s /home/$USER /home/daniel
grep -A8 "^\[usim\]" ~/.config/srsran/ue.conf          # IMSI 001010123456780, milenage
grep -E "dl_earfcn|n_prb" ~/.config/srsran/enb.conf     # EARFCN 3350
```
Recuerda (guía §7): con `sudo`, srsenb/srsue leen `/root/.config/srsran/`; por eso los comandos pasan los archivos y el MME por línea de comandos.

### Fase 6 — Verificación con ZMQ (sin USRP)

**6a (opcional, ~700 MB): banco completo de dos celdas.** Solo si el usuario lo pide. Valida que la laptop reproduce el banco de la VM.
```bash
sudo apt install -y gnuradio xvfb python3-pip && pip3 install pandas scikit-learn matplotlib
grep -m1 "samp_rate =" ~/intra_enb.py      # 5.76e6
cd ~/sweep && sudo python3 orquestador.py --modo s1 --perfil escalones --salida ~/prueba_nativo --solo 2
```
OK: `ok · 8 handovers · S1 8/8 completos · UE 8 HO · … RRC ≤ 5 ms` (en la VM: 8 HO, RRC 3,14 ms).
Antes de correr: cargador enchufado y perfil de energía "Rendimiento".

**6b (siempre; hazla antes que la 6a): prueba mínima sin GNU Radio, sin descarga extra.** una celda por ZMQ, eNB y UE conectados directamente (sin broker), contra Open5GS. Comprueba eNB + núcleo + UE antes del laboratorio.
```bash
# Terminal 1 — eNB (sale por 2101, escucha al UE en 2001)
sudo srsenb --enb_files.rr_config=/home/daniel/.config/srsran/rr_enb1.conf --enb.enb_id=0x19B --enb.n_prb=25 \
  --enb.mme_addr=127.0.0.2 --enb.gtp_bind_addr=127.0.1.1 --enb.s1c_bind_addr=127.0.1.1 \
  --rf.device_name=zmq --rf.device_args="tx_port=tcp://*:2101,rx_port=tcp://localhost:2001,id=enb,base_srate=5.76e6"
# Terminal 2 — UE (sale por 2001, escucha al eNB en 2101)
sudo ip netns add ue1 2>/dev/null
sudo srsue --rf.device_name=zmq --rf.device_args="tx_port=tcp://*:2001,rx_port=tcp://localhost:2101,id=ue,base_srate=5.76e6" --gw.netns=ue1
# Terminal 3
sudo ip netns exec ue1 ping -c 10 10.45.0.1
```
OK: el UE imprime `Network attach successful` y el ping responde. Si `srsue` no toma la USIM correcta, pásale `--usim.imsi`, `--usim.k`, `--usim.opc` y `--usim.algo=milenage` con los datos del abonado. El MME debe registrar el eNB: `sudo grep "eNB-S1 accepted" /var/log/open5gs/mme.log | tail -1`.

### Fase 7 — USRP en laboratorio

Sigue la guía §13 con estos cambios por ser nativo:
- No hay filtros USB de VirtualBox: basta `lsusb` y `lsusb -t` (debe decir **5000M**; si dice 480M, cambiar de puerto).
- Si `uhd_find_devices` solo funciona con sudo, faltan reglas udev: `dpkg -L uhd-host | grep rules`, copiar a `/etc/udev/rules.d/` y `sudo udevadm control --reload-rules && sudo udevadm trigger`.
- Antes de cualquier transmisión, el usuario confirma que hay 30–40 dB de atenuación entre TX y RX.

Reparto para la etapa 4 (las dos laptops son intercambiables):

| Laptop "eNB" (NI 2901) | Laptop "UE" (B200) |
|---|---|
| Open5GS activo + `srsenb ... --rf.device_name=uhd --rf.device_args="serial=<SERIAL_2901>" --enb.mme_addr=127.0.0.2` | `srsue ... --rf.device_name=uhd --rf.device_args="serial=<SERIAL_B200>" --gw.netns=ue1` |
| | `sudo ip netns exec ue1 ping -c 20 10.45.0.1` |

- No hace falta red entre las laptops: el UE llega al núcleo a través del eNB por el cable de RF.
- Muchas `U`/`O` en consola: bajar a `--enb.n_prb=15`, cerrar programas, rendimiento al máximo. Si sigue: **plan B**, los dos USRP en una sola laptop (eNB y UE en la misma máquina, 15 PRB).
- Evidencia para el anexo: fotos del montaje con atenuadores visibles, capturas de `uhd_usrp_probe`, la tabla del tono (etapa 3) y la consola del UE con `Network attach successful`. Declarar en el informe: enlace conducido, sin emisión al aire.
