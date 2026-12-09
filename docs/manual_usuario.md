# Manual de usuario

Todos los comandos se escriben desde la raíz del repositorio (`cd ~/mro-lte`). Lo que toca el banco necesita
`sudo`. El ML, el gemelo, el controlador y el predictor corren sin root y sin el banco.

## 1. Correr un escenario

El orquestador arranca todo en orden estricto:
**núcleo (srsEPC u Open5GS) → srsENB → broker GNU Radio → srsUE**. Luego mueve las ganancias del broker para
emular el desplazamiento del usuario, para todo y extrae el dataset.

```bash
python3 sweep/orquestador.py --listar --modo s1 --perfil escalones     # ver los 96 escenarios (no lanza nada)
sudo python3 sweep/orquestador.py --modo s1 --perfil escalones --solo 2 --salida ~/prueba
```

El escenario 2 es `a3-2_hys-0_ttt-128_medio_esc_s1` (offset 1 dB, histéresis 0, TTT 128 ms, velocidad media).
Tarda unos 3 minutos y deja:

```
~/prueba/
├── bitacora.csv               2,a3-2_hys-0_ttt-128_medio_esc_s1,ok,8,164.1,...   ← 8 handovers
├── dataset_completo.csv       una fila por handover (disparo, inicio, éxito, duración, RNTI, PCI…)
└── 002_a3-2_hys-0_ttt-128_medio_esc_s1/
    ├── enb1.log  enb2.log  ue.log  broker.out  ping.out  *.out
    ├── ganancias.csv          ganancias g0/g1 del broker en el tiempo
    └── dataset.csv
```

| Opción | Para qué |
|---|---|
| `--modo intra` / `s1` | intra: srsEPC + un srsENB con dos celdas. s1: Open5GS + dos srsENB (handover por el MME) |
| `--perfil rampa` / `escalones` / `oscilante` / `traza` | movimiento del usuario |
| `--solo N`, `--desde N`, `--hasta N`, `--ids 1-40,67` | qué escenarios correr |
| `--cfgs 2:4:128,6:0:480` + `--velocidad medio` | solo esas configuraciones A3 (a3 y hys en pasos de 0,5 dB de `rr.conf`) |
| `--traza archivo.csv` | perfil traza: CSV `t_s,g0,g1` (por ejemplo, los de `controlador/validacion_banco/fase4/trazas/`) |
| `--como-tanda1` | rampa con la temporización de la tanda 1 |
| `--ganancias-vivo` | escribe `ganancias_vivo.csv` en tiempo real (lo usa la web) |

Antes de correr:
- **Modo S1:** Open5GS activo (`systemctl is-active open5gs-mmed`). Si no lo está, el orquestador avisa y sale.
- **Modo intra:** Open5GS parado (`sudo systemctl stop 'open5gs-*' mongod`), porque srsEPC usa el mismo puerto S1.
- El espacio de nombres `ue1` del UE lo crea el orquestador si falta.

## 2. Barrido completo y cierre

Un barrido es la rejilla completa: 4 offsets × 2 histéresis × 4 TTT × 3 velocidades = 96 escenarios, de unos
2,5–3 min cada uno (4–5 h en total). Se puede cortar y retomar con `--desde`.

```bash
sudo python3 sweep/orquestador.py --modo intra --perfil escalones --salida ~/barrido_esc
```

**Cierre.** Se mide la carga de cada escenario y se arman los datasets. Hay que hacerlo siempre, porque un
escenario con el UE cargado no se puede comparar con uno limpio.

```bash
python3 sweep/medir_carga.py ~/barrido_esc        # → carga_escenarios.csv: periodo del RRC y TTT efectivo
python3 sweep/medir_margen.py ~/barrido_esc       # → margen_escenarios.csv: margen A3 que mide el UE (escalones)
python3 sweep/cerrar_barrido.py ~/barrido_esc     # → dataset_final.csv y dataset_escenarios.csv (incluye los sin HO)
```

**Repeticiones.** Los escenarios con `periodo_rrc_ms > 5` (cargados) se repiten con `--ids` en otra carpeta y
luego se juntan. `juntar_tanda.py` se queda con la corrida limpia de cada escenario y escribe `corridas.csv`:

```bash
sudo python3 sweep/orquestador.py --modo intra --perfil escalones --ids 1-18,40 --salida ~/barrido_esc_rep
python3 sweep/juntar_tanda.py ~/tanda_final ~/barrido_esc ~/barrido_esc_rep     # destino primero, luego orígenes
python3 sweep/medir_carga.py ~/tanda_final && python3 sweep/cerrar_barrido.py ~/tanda_final
```

`bash sweep/diag.sh ~/barrido_esc` junta en `/tmp/diag.txt` lo necesario para diagnosticar una corrida que falló.

## 3. Carga controlada del terminal

En Ubuntu nativo el UE evalúa el RRC cada 1,07 ms, lejos del rango de la VM con el que se entrenó el modelo
(1,87–83 ms). Para reproducir la carga se usa `g11-ue-carga`. Pasa los hilos de srsUE a SCHED_OTHER y los mete en
un cgroup con `cpu.max`. `stress-ng` o `yes` **no** sirven, porque srsUE corre en SCHED_FIFO.

| Nivel | CPU del UE | cgroup `cuota/periodo` (µs) | Intervalo RRC medido |
|---|---|---|---|
| ninguna | 4 GHz | — | 1,06 ms |
| media | 0,8 GHz | 2000 / 25000 | ≈ 24 ms |
| alta | 0,8 GHz | 2000 / 50000 | ≈ 49 ms |

```bash
PID=$(pgrep -x srsue)
sudo taskset -a -cp 5 $PID && sudo cpupower frequency-set -u 800MHz
sudo g11-ue-carga aplicar $PID 2000 25000       # media
sudo g11-ue-carga estado
sudo g11-ue-carga quitar && sudo cpupower frequency-set -u 4056MHz
```

La web y los runners de `controlador/validacion_banco/` lo hacen solos. No usar cuotas de 1000 µs: cuantizan el RRC.

## 4. Dataset y entrenamiento

```bash
python3 ml/armar_dataset.py                 # data/vm/{tanda1,tanda2,rampa_limpia} → data/corridas_todas.csv (354)
python3 ml/ver_dataset.py                   # 8 filas de muestra
python3 ml/entrenar_modelos.py              # 6 modelos × 2 conjuntos de features, CV 5×10 (~40 s)
python3 web/entrenar.py                     # RF de la web → web/modelo_rf.joblib + modelo_meta.json (88,9 % / 0,968)
python3 ml/graficos_resumen.py docs/img     # figuras resumen (requiere matplotlib)
```

Para entrenar con un barrido nuevo, copiar sus `carga_escenarios.csv` / `corridas.csv` en la misma estructura que
`data/vm/` y pasar la carpeta: `python3 ml/armar_dataset.py CARPETA salida.csv`.

**Gemelo y reentrenamiento:**

```bash
python3 gemelo/gemelo.py                    # prueba rápida
python3 gemelo/validar.py --semillas 20     # vs. las 411 corridas reales → gemelo/resultados/
python3 gemelo/generar.py sintetico         # 20 000 corridas del gemelo (minutos)
python3 gemelo/generar.py traza --por-traza 40
cd ml/ml2
python3 entrenar_ml2.py                     # experimentos E0–E6 (~4 min)
python3 pesos_gemelo.py && python3 mro_fuera.py
python3 final_ml2.py                        # modelos del controlador (~2 min; ~70 MB entre los dos)
```

## 5. Web: Predictor de handover MRO

```bash
python3 web/servidor.py                     # http://localhost:8000
# o como servicio: systemctl --user restart g11-demo   (ver manual de instalación)
```

| Página | Qué hace |
|---|---|
| `/` En vivo | Lanza una corrida real del banco (presets o A3/hys/TTT/carga), la sigue en vivo, sella P(HO) al final del calentamiento y la compara con lo medido |
| `/replay?run=ID&vel=2` | Reproduce una corrida guardada |
| `/predictor` | P(HO) del Random Forest para cualquier umbral, TTT, RRC y velocidad, sin el banco |
| `/arquitectura` | Diagrama del proyecto |
| `/dashboard` | Resultados: gemelo, modelo ML, explorador, controlador, repositorio de corridas |

Las corridas en vivo necesitan el banco instalado y las reglas sudo de `banco/sistema/99-g11.sudoers.ejemplo`
(el servidor corre como usuario normal y pide `sudo -n`). Sin eso, el predictor y el dashboard funcionan igual.

## 6. Controlador MRO en lazo cerrado

1. Generar el modelo una vez: `cd ml/ml2 && python3 final_ml2.py`.
2. En la web, lanzar una corrida con la carga deseada (p. ej. preset "Defecto · media"). Así el controlador tiene
   un RRC medido.
3. Botón **Controlador MRO** (o `GET /controlador?carga=media`). Muestra el top 5 de configuraciones con su
   P(correcto), el RRC usado y el default de srsRAN.
4. **Lanzar con esta configuración.** La corrida queda en el historial con `origen = controlador`. Cada corrida
   nueva actualiza el RRC que usará la decisión siguiente.

Sin la web: `python3 controlador/agente.py evaluar` evalúa la política en el gemelo (150 contextos).
`controlador/validacion_banco/fase4b/correr_b.py` repite la comparación en srsRAN real (72 corridas, unas 3 h).

## 7. Problemas frecuentes

| Síntoma | Causa | Qué hacer |
|---|---|---|
| `carga_escenarios.csv` con `periodo_rrc_ms > 5` (o `⚠` en la consola) | El UE va cargado: el TTT efectivo se estira (`TTT × periodo`) y faltan handovers | Repetir esos escenarios con `--ids`. Cerrar programas (navegador), no tener dos bancos a la vez. En una VM, mantener la ventana al frente |
| `rm: no se puede borrar … Permiso denegado` en una carpeta de resultados | Los logs los escribe root | `sudo rm -rf ~/prueba/NNN_*`. El orquestador hace `chown` al terminar, pero una corrida cortada queda como root |
| `Open5GS no está activo` | Modo S1 sin núcleo | `sudo systemctl start mongod open5gs-mmed` |
| Modo intra: `epc_no_arranca` o eNB sin S1 | Open5GS ocupa el puerto S1-MME | `sudo systemctl stop 'open5gs-*' mongod` |
| `libsrsran_rf.so.0: cannot open shared object` | Falta indexar `/usr/local/lib` | `sudo ldconfig` |
| El eNB abre 1 canal en vez de 2 | Con `sudo` lee el `rr.conf` de `/root` | Pasar `--enb_files.rr_config` (el orquestador ya lo hace) |
| UE en `Attaching UE…` después de reiniciar el eNB | Sockets ZMQ viejos en el broker | Reiniciar todo en orden (núcleo → eNB → broker → UE) |
| `pkill -f srsue` mata la terminal o el orquestador | El patrón aparece en su propia línea de comandos | Partir la palabra: `pkill -9 -f "srs""ue"` |
| `OSError: Address already in use` en :8000 | El servicio `g11-demo` ya está corriendo | `systemctl --user restart g11-demo` en vez de lanzarlo a mano |
| `/controlador` responde 404 | No hay corrida válida con esa carga | Lanzar antes una corrida con esa carga |
| `/controlador` con error de `modelo_ml2_mro.joblib` | El modelo no está en el repo | `cd ml/ml2 && python3 final_ml2.py` |
| La web no lanza corridas (`sudo: se requiere una contraseña`) | Faltan las reglas NOPASSWD, o apuntan a otra ruta del orquestador | Ajustar `/etc/sudoers.d/99-g11` a la ruta real de `sweep/orquestador.py` |
| `uhd_find_devices`: `No devices found` | Otro proceso tiene abierto el USRP | Cerrar `uhd_fft` o `srsenb` (el B200 admite un solo proceso) |
| Se cuelga con 8 GB de RAM | Más de dos bancos en paralelo | Como mucho dos instancias; no hay swap |
