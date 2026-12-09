# Lecciones aprendidas (borrador)

> Borrador armado a partir del código, los comentarios y los README de cada fase. Pendiente de revisión del grupo.

## Técnicas: el banco

1. **Medir la carga en cada escenario, no suponerla.** srsUE cuenta el time-to-trigger en llamadas a
   `rrc.run_tti()`, suponiendo una por milisegundo. Cuando la pila del UE va con retraso, agrupa varios ms por
   llamada y el TTT real se estira: `TTT efectivo ≈ TTT × intervalo del RRC`. En la tanda 2, TTT 480 y 1024 ms no
   dieron ningún handover la noche en que la VM iba cargada, y sí lo dieron a la mañana siguiente. Desde entonces
   `medir_carga.py` corre en todo cierre y los escenarios con más de 5 ms se repiten.
2. **La carga explica más que la configuración.** Sin el intervalo del RRC, ningún modelo pasa del 70 %
   (baseline 68,6 %). Con él, todos superan el 85 %. En el modelo ml2 las dos features más importantes son el TTT efectivo (0,38) y el
   intervalo del RRC (0,25).
3. **Bajo carga, la vecina también se mide más lento.** Con 24 ms de RRC el UE tarda unos 6,5 s en ver la
   condición A3 tras el escalón, frente a 0,7 s sin carga. La ventana útil se acorta además del TTT, y eso solo
   se vio midiéndolo en los `ue.log` (`gemelo/retraso_a3.py`).
4. **El hipervisor era una fuente de carga oculta.** Windows pasaba la VM a los núcleos de eficiencia cuando su
   ventana no estaba al frente. En Ubuntu nativo el RRC baja a 1,07 ms y el handover a unos 60 ms (218–360 ms en la VM).
5. **La carga tiene que ser reproducible.** `stress-ng` y `yes` no afectan a srsUE porque corre en SCHED_FIFO.
   Funcionó pasar sus hilos a SCHED_OTHER y limitarlos con un cgroup `cpu.max` (`g11-ue-carga`). Las cuotas de
   1000 µs cuantizan el RRC.
6. **El margen del banco no es el nominal.** Los escalones dan 6,02 dB teóricos, pero el UE mide 5,46 dB:
   un umbral de 6 dB nunca dispara y uno de 5 dB queda en el límite. El dataset del ML filtra `umbral < 5,46`.
7. **Menos ancho de banda, más estabilidad.** Con 50 PRB a 23,04 MS/s el uplink se ahogaba (RTT de segundos,
   0 informes). 25 PRB a 5,76 MS/s dividió el cómputo por cuatro. El broker tenía que usar el mismo `samp_rate`.
8. **Para ver ping-pong, la señal tiene que quedarse quieta.** En el perfil oscilante el UE no informa mientras
   la señal se mueve. Los escalones (mesetas de varios segundos) dieron ida y vuelta limpias.
9. **El handover entre eNB necesita el MME.** srsRAN 4G no implementa X2 y srsEPC no soporta S1 handover. Hubo
   que pasar a Open5GS. Se comprueba que es S1 porque el NCC y el C-RNTI cambian en cada traspaso.
10. **srsENB no reconfigura `measConfig` en caliente.** `rr.conf` se lee al arrancar, así que el controlador
    decide **entre corridas**. En una red real sería un RRCConnectionReconfiguration por UE.

## Técnicas: datos y modelos

11. **El gemelo sirve si se valida contra lo real.** Reproduce el 95,1 % de las corridas con carga medida. Sumarlo
    al entrenamiento con peso α = 0,25 mejora la generalización a fuentes no vistas (84,2 → 90,5 %). Sin ese peso,
    32 200 corridas del gemelo contra unas 300 reales dominan el modelo y bajan el AUC.
12. **Validar por grupos, no por filas.** La misma configuración repetida en dos tandas no puede caer en train y test
    a la vez (`StratifiedGroupKFold`, grupo = escenario). Dejar una fuente entera fuera es la prueba más honesta.
13. **Las clases MRO dependen del perfil.** "Más de 1 HO = ping-pong" vale para escalones, pero en la rampa 2 HO
    es una ida y vuelta correcta. Se unificó la regla en `generar.clase_general` y `entrenar_ml2.clase`.
14. **Semillas deterministas.** El gemelo usaba `hash()` (aleatorio por proceso en Python) y los resultados
    variaban ±1 corrida. Se pasó a `crc32` y ahora `validar.py` y `generar.py` se reproducen byte a byte.
15. **Cuidado con los artefactos del runner.** En fase 4 hubo handovers después de la marca de cierre: se quitaba la
    carga al cerrar y el UE, de vuelta a 1 ms, traspasaba. Se cuentan solo los HO antes del cierre y la carga se
    mantiene hasta `detenido`.

## De proceso

16. **Respaldar antes de tocar.** Hubo snapshots de la VM antes de Open5GS y del USRP, y respaldos del
    orquestador antes de cada perfil nuevo. Cada cambio grande se pudo revertir.
17. **Todo como root deja trampas.** Los logs quedan a nombre de root (`sudo rm -rf`), con `sudo` srsRAN lee
    `/root/.config/srsran`, y el `chown` del orquestador tenía el usuario fijo. Ahora el dueño sale de `SUDO_USER`.
18. **`pkill -f` se mata a sí mismo.** Si el patrón aparece en la línea de comandos del propio script, lo
    termina. Partir la palabra (`"srs""ue"`).
19. **Radio solo por cable.** El USRP validó que la ganancia del broker equivale a dB reales (1,00 dB/dB) y que la
    portadora LTE ocupa 4,52 MHz. Para attach, ping y BLER por radio hacen falta dos USRP y atenuadores para 2,6 GHz.
20. **Privacidad de los datos de campo.** El drive test registra la ubicación con hora exacta de quien lo hizo.
    El repositorio publica los curados sin coordenadas.

## Limitaciones a declarar

- Canal emulado sin desvanecimiento. El RSRP bajo ZMQ no tiene sentido absoluto: solo se usan diferencias.
- Ningún perfil produce handover prematuro.
- El controlador se evaluó sobre todo en el gemelo, con un modelo que vio datos del gemelo (resultado optimista).
  En srsRAN real la muestra es de 27 contextos.
- Las duraciones de handover del banco no son comparables con las de una red comercial. Solo se comparan entre sí.
