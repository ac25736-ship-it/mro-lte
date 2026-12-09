# Manual de instalación (Ubuntu 22.04 nativo)

Probado en una HP 15 (Ryzen 5 5500U, 6 núcleos/12 hilos, 8 GB de RAM sin swap) con **Ubuntu 22.04.5**, kernel 6.8 y
GCC 11.4. La versión anterior del banco corrió en una VM VirtualBox; en nativo el UE evalúa el RRC cada 1,07 ms
(contra 2–3 ms en la VM) y el handover dura unos 60 ms (contra 218–360 ms).

| Componente | Versión usada |
|---|---|
| srsRAN 4G | commit `bef8680` (10/09/2026, versión 25.10.0 según el código), con ZeroMQ y UHD |
| UHD | 4.1.0.5 (paquetes de Ubuntu) |
| GNU Radio | 3.10.1.1 (paquetes de Ubuntu) |
| Open5GS | 2.8.0 (PPA `open5gs/latest`) |
| MongoDB | 8.0 (repo oficial, necesita CPU con AVX) |
| Python | 3.10.12 + `requirements.txt` |

Requisitos: CPU con AVX (`grep -c avx /proc/cpuinfo` > 0) y unos 30 GB libres. Para el USRP hace falta USB 3.0
(`lsusb -t` debe mostrar un bus `xhci_hcd … 5000M`).

## 1. Dependencias y UHD

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y build-essential cmake make gcc g++ pkg-config git curl gnupg \
     libfftw3-dev libmbedtls-dev libboost-program-options-dev libconfig++-dev \
     libsctp-dev libzmq3-dev libuhd-dev uhd-host iperf3 xvfb python3-pip
sudo uhd_images_downloader -t b2xx      # imágenes FPGA del B200/B210 (solo si se usará el USRP)
uhd_config_info --version               # → UHD 4.1.0.5
```

## 2. srsRAN 4G en el commit fijado

```bash
# El commit fijado no está en ninguna rama ni tag público (el tag release_23_11 es eea87b1),
# pero GitHub lo entrega por hash:
mkdir -p ~/srsRAN_4G && cd ~/srsRAN_4G && git init
git fetch --depth 1 https://github.com/srsran/srsRAN_4G.git bef8680d5f9714f3e040e6f9cbc88d7888439b6d
git checkout FETCH_HEAD
git log -1 --format='%h %s'                     # → bef8680 Merge branch 'next' into agpl_next
mkdir -p build && cd build
cmake ../ 2>&1 | grep -iE "uhd|zeromq|zmq"      # UHD y ZeroMQ tienen que aparecer como encontrados
grep -i zeromq CMakeCache.txt                    # debe decir ZEROMQ_FOUND:INTERNAL=TRUE
make -j4                                         # -j4 con 8 GB de RAM; ~20 min
sudo make install && sudo ldconfig               # sin ldconfig: "libsrsran_rf.so.0: cannot open"
ls /usr/local/lib/libsrsran_rf_*                 # libsrsran_rf_uhd.so y libsrsran_rf_zmq.so
srsenb --version | grep Version                  # → Version 25.10.0
```

**Configuraciones.** El orquestador lanza srsENB/srsUE/srsEPC con `sudo`, así que leen `/root/.config/srsran/`.
El resto de la configuración (rr.conf, PRB, puertos ZMQ, MME, logs) se pasa por línea de comandos.

```bash
srsran_install_configs.sh user          # SIN sudo → ~/.config/srsran (configs del usuario)
sudo srsran_install_configs.sh user     # CON sudo → /root/.config/srsran (las que leen los binarios con sudo)
cp ~/mro-lte/banco/srsran/{enb,ue,epc,sib,rb,rr}.conf ~/mro-lte/banco/srsran/user_db.csv ~/.config/srsran/
```

> Si corres `srsran_install_configs.sh` solo con `sudo`, las configs del usuario quedan en `/root` y el eNB lee otro
> `rr.conf`. Por eso el orquestador siempre pasa `--enb_files.rr_config` explícito.

## 3. MongoDB 8 y Open5GS (solo para el modo S1)

```bash
curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc | \
     sudo gpg -o /usr/share/keyrings/mongodb-server-8.0.gpg --dearmor
echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu jammy/mongodb-org/8.0 multiverse" | \
     sudo tee /etc/apt/sources.list.d/mongodb-org-8.0.list
sudo apt update && sudo apt install -y mongodb-org && sudo systemctl enable --now mongod
sudo add-apt-repository -y ppa:open5gs/latest && sudo apt update && sudo apt install -y open5gs
```

**MME.** Respalda el original y copia el del repo. Los cambios frente al de fábrica son mcc 999 → 001,
mnc 70 → 01 y tac 1 → 7, en GUMMEI y TAI. S1AP escucha en 127.0.0.2.

```bash
sudo cp /etc/open5gs/mme.yaml /etc/open5gs/mme.yaml.orig
sudo cp ~/mro-lte/banco/open5gs/mme.yaml /etc/open5gs/mme.yaml
sudo systemctl restart open5gs-mmed
```

**Abonado** (valores de laboratorio, los mismos de `banco/srsran/ue.conf`):

```bash
wget https://raw.githubusercontent.com/open5gs/open5gs/main/misc/db/open5gs-dbctl && chmod +x open5gs-dbctl
./open5gs-dbctl add 001010123456780 00112233445566778899aabbccddeeff 63BFA50EE6523365FF14C1F45F88737D
```

> srsEPC (modo intra) y Open5GS usan el mismo puerto S1-MME 36412. Para el modo intra:
> `sudo systemctl stop 'open5gs-*' mongod`. Para el S1: `sudo systemctl start mongod open5gs-mmed` (o reiniciar).

## 4. GNU Radio (broker)

```bash
sudo apt install -y gnuradio          # 3.10.1.1 en Ubuntu 22.04
gnuradio-config-info --version
```

El orquestador lanza el flowgraph ya compilado (`banco/gnuradio/intra_enb.py`) bajo `xvfb-run`, sin ventana.
Para editarlo: `gnuradio-companion banco/gnuradio/handover_broker.grc` y luego regenerarlo con
`grcc banco/gnuradio/handover_broker.grc -o banco/gnuradio/`.

## 5. Entorno Python

```bash
cd ~/mro-lte
python3 -m pip install --user -r requirements.txt
python3 -c "import sklearn, numpy, pandas; print(sklearn.__version__, numpy.__version__, pandas.__version__)"
# → 1.7.2 1.26.4 2.3.3
```

No hace falta venv. Si se usa uno, el orquestador corre con el `python3` del sistema bajo `sudo` y solo usa la stdlib.

## 6. Carga controlada del UE y servicio de la web (opcional)

```bash
sudo install -m 755 banco/sistema/g11-ue-carga /usr/local/sbin/g11-ue-carga
sudo apt install -y linux-tools-common linux-tools-$(uname -r)       # cpupower

# Reglas sudo NOPASSWD para la web (editar USUARIO y RUTA_REPO; borrar al terminar el proyecto)
sudo visudo -f /etc/sudoers.d/99-g11            # pegar el contenido de banco/sistema/99-g11.sudoers.ejemplo

# Servicio de usuario de la web (asume el repo en ~/mro-lte)
mkdir -p ~/.config/systemd/user && cp banco/sistema/g11-demo.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now g11-demo
```

## 7. Verificación

```bash
python3 sweep/orquestador.py --listar --modo s1 --perfil escalones | head -3    # lista los 96 escenarios, no lanza nada
sudo python3 sweep/orquestador.py --modo s1 --perfil escalones --solo 2 --salida ~/prueba
cat ~/prueba/bitacora.csv
# id,nombre,estado,handovers,...
# 2,a3-2_hys-0_ttt-128_medio_esc_s1,ok,8,...      ← 8 handovers S1 en unos 3 minutos
```

Referencia en `data/ejemplos/s1_nativo/`: 8 handovers de 58,6–71,4 ms con RRC de 1,07 ms.
