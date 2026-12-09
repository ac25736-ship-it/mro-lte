#!/usr/bin/env python3
"""Curado del drive test G11 (G-NetTrack) -> CSV estandar + eventos + KPIs + propagacion Bitel.

Uso (desde la carpeta drivetest/):
    python3 limpiar.py                # lee crudos/, escribe curados/
    python3 limpiar.py --crudos X --salida Y

En el repositorio público no están crudos/ y los curados no traen lat/lon/gps_acc_m
(ver README.md): este script documenta cómo se generaron.

Requiere: pandas, numpy (las mismas versiones del proyecto: numpy 1.26.4).

Notas del formato G-NetTrack (verificadas en los 7 archivos):
  - separador ';' y una columna vacia al final (termina en ';').
  - una muestra por segundo (sys_time = AAAAMMDDhhmmss, hora local Lima).
  - en LTE la columna 'rssi' es el RSRP de la servidora (dBm); 'rssi_strongest' es el
    RSRP de la vecina mas fuerte, SIN su PCI. 2147483647 = invalido.
  - 'rssnr' = SINR; en Claro 41-78 % de las muestras valen 2147483647 (invalido).
  - lat/long = -1 cuando no hay GPS.
  - call_state siempre IDLE: el log no da el estado RRC. 'data_act' (IN/OUT/INOUT) es lo
    mas cercano a "modo conectado". Un cambio de celda NO es necesariamente un handover:
    puede ser reseleccion en idle.
"""
import argparse, json, os
import numpy as np
import pandas as pd

INVALIDO = 2_147_483_647

# nombre de archivo -> (operador, modo, descripcion)
RECORRIDOS = {
    "caminando_claro":     ("Claro", "caminando",     "Caminata Centro de Lima, 02/11"),
    "caminando_bitel":     ("Bitel", "caminando",     "Caminata Centro de Lima, 02/11 (misma ruta que Claro)"),
    "bus_claro":           ("Claro", "bus",           "Bus urbano, 13/11 manana"),
    "combi_claro":         ("Claro", "combi",         "Combi, 13/11 mediodia"),
    "bus_bitel":           ("Bitel", "bus",           "Bus urbano, 13/11 noche; GPS 69 %"),
    "metropolitano_entel": ("Entel", "metropolitano", "Metropolitano, 14/11 manana; casi todo con datos activos"),
    "taxi_entel":          ("Entel", "taxi",          "Taxi, 14/11 03:07 (red descargada)"),
}
PINGPONG_S = 10      # A->B->A en <= 10 s
VENTANA_S = 15       # ventana de traza de margen alrededor de cada cambio


def hav(lat1, lon1, lat2, lon2):
    r = 6_371_000.0
    p = np.radians
    a = np.sin(p(lat2 - lat1) / 2) ** 2 + np.cos(p(lat1)) * np.cos(p(lat2)) * np.sin(p(lon2 - lon1) / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def num(s):
    x = pd.to_numeric(s, errors="coerce")
    return x.where(x.abs() < 1e9)


def curar(path, nombre):
    op, modo, _ = RECORRIDOS[nombre]
    d = pd.read_csv(path, sep=";", dtype=str)
    d = d.loc[:, ~d.columns.str.startswith("Unnamed")]
    t = pd.to_datetime(d["sys_time"], format="%Y%m%d%H%M%S")
    lat, lon = num(d["lat"]), num(d["long"])
    gps_ok = (lat != -1) & lat.notna() & (lat.abs() <= 90)
    lat, lon = lat.where(gps_ok), lon.where(gps_ok)

    o = pd.DataFrame({
        "recorrido": nombre, "operador": op, "modo": modo,
        "timestamp": t.dt.strftime("%Y-%m-%dT%H:%M:%S"),
        "t_s": (t - t.iloc[0]).dt.total_seconds().astype(int),
        "lat": lat, "lon": lon, "gps_acc_m": num(d["accuracy"]).where(gps_ok),
        "tech": d["tech"], "band": num(d["band"]).where(lambda x: x > 0),
        "earfcn": num(d["arfcn"]).where(lambda x: x > 0),
        "tac": num(d["lac_tac"]), "enb": num(d["node_id"]), "cid": num(d["cid"]),
        "pci_serv": num(d["psc_pci"]),
        "rsrp_serv_dbm": num(d["rssi"]), "rsrq_serv_db": num(d["rsrq"]), "sinr_db": num(d["rssnr"]),
        "rsrp_vec_dbm": num(d["rssi_strongest"]),
        "pci_vec": np.nan,                       # G-NetTrack Lite no lo registra
        "n_vecinas_lte": num(d["lte_neighbors"]),
        "datos_activos": d["data_act"].isin(["IN", "OUT", "INOUT"]).astype(int),
    })
    # LTE con rsrp fuera de rango -> invalido
    o.loc[(o.tech != "LTE") | ~o.rsrp_serv_dbm.between(-150, -30), ["rsrp_serv_dbm", "rsrq_serv_db", "sinr_db"]] = np.nan
    o.loc[~o.rsrp_vec_dbm.between(-150, -30), "rsrp_vec_dbm"] = np.nan
    o["margen_db"] = o.rsrp_vec_dbm - o.rsrp_serv_dbm

    # velocidad desde GPS (diferencias de 1-9 s, tope 120 km/h, mediana movil 5 s)
    v = np.full(len(o), np.nan)
    g = o[gps_ok].copy()
    if len(g) > 2:
        dist = hav(g.lat.values[:-1], g.lon.values[:-1], g.lat.values[1:], g.lon.values[1:])
        dt = np.diff(g.t_s.values).astype(float)
        vv = np.where((dt > 0) & (dt < 10), dist / np.where(dt > 0, dt, 1) * 3.6, np.nan)
        vv[vv > 120] = np.nan
        v[np.where(gps_ok)[0][1:]] = vv
    o["vel_kmh"] = pd.Series(v).rolling(5, center=True, min_periods=1).median().round(1)

    # celda servidora (eNB-cid) y cambios
    o["ecgi"] = o.enb.astype("Int64").astype(str) + "-" + o.cid.astype("Int64").astype(str)
    valida = o.tech.eq("LTE") & o.enb.notna()
    o.loc[~valida, "ecgi"] = pd.NA
    ff = o.ecgi.ffill()
    cambio = (ff != ff.shift()) & ff.shift().notna() & valida
    o["evento_cambio"] = cambio.astype(int)
    o["interfrec"] = (cambio & (o.earfcn != o.earfcn.where(valida).ffill().shift())).astype(int)

    # tabla de eventos
    idx = np.where(cambio.values)[0]
    ev = []
    ult_ok = {}
    for k, i in enumerate(idx):
        j = i - 1
        while j >= 0 and not valida.iloc[j]:
            j -= 1
        if j < 0:
            continue
        ev.append(dict(
            recorrido=nombre, operador=op, modo=modo, timestamp=o.timestamp.iloc[i], t_s=o.t_s.iloc[i],
            ecgi_origen=o.ecgi.iloc[j], ecgi_destino=o.ecgi.iloc[i],
            pci_origen=o.pci_serv.iloc[j], pci_destino=o.pci_serv.iloc[i],
            earfcn_origen=o.earfcn.iloc[j], earfcn_destino=o.earfcn.iloc[i],
            interfrec=int(o.earfcn.iloc[j] != o.earfcn.iloc[i]),
            rsrp_antes_dbm=o.rsrp_serv_dbm.iloc[j], rsrp_despues_dbm=o.rsrp_serv_dbm.iloc[i],
            rsrp_vec_antes_dbm=o.rsrp_vec_dbm.iloc[j], margen_antes_db=o.margen_db.iloc[j],
            vel_kmh=o.vel_kmh.iloc[i], lat=o.lat.iloc[i], lon=o.lon.iloc[i],
            datos_activos_pm3s=int(o.datos_activos.iloc[max(0, i - 3):i + 4].any()),
        ))
    e = pd.DataFrame(ev)
    if len(e):
        e["permanencia_previa_s"] = e.t_s.diff().fillna(e.t_s.iloc[0])
        pp = np.zeros(len(e), int)
        for k in range(1, len(e)):
            if e.ecgi_destino.iloc[k] == e.ecgi_origen.iloc[k - 1] and e.t_s.iloc[k] - e.t_s.iloc[k - 1] <= PINGPONG_S:
                pp[k] = 1
        e["ping_pong"] = pp
        e.insert(0, "evento_id", [f"{nombre}_{k:03d}" for k in range(len(e))])

    # trazas de margen +-VENTANA_S alrededor de cada cambio (para perfil 'traza' del gemelo / srsRAN)
    tr = []
    for _, r in e.iterrows() if len(e) else []:
        w = o[(o.t_s >= r.t_s - VENTANA_S) & (o.t_s <= r.t_s + VENTANA_S)]
        tr.append(pd.DataFrame({"evento_id": r.evento_id, "t_rel_s": w.t_s - r.t_s,
                                "rsrp_serv_dbm": w.rsrp_serv_dbm, "rsrp_vec_dbm": w.rsrp_vec_dbm,
                                "margen_db": w.margen_db, "ecgi": w.ecgi, "vel_kmh": w.vel_kmh}))
    tr = pd.concat(tr) if tr else pd.DataFrame()

    # KPIs
    dur = (o.t_s.iloc[-1]) / 60
    dist_km = np.nansum(o.vel_kmh.fillna(0) / 3600) if gps_ok.any() else np.nan
    intra = e[e.interfrec == 0] if len(e) else e
    k = dict(
        recorrido=nombre, operador=op, modo=modo, inicio=o.timestamp.iloc[0], duracion_min=round(dur, 1),
        muestras=len(o), gps_pct=round(100 * gps_ok.mean()), dist_km_gps=round(dist_km, 1),
        vel_mediana_kmh=o.vel_kmh.median(), vel_p90_kmh=o.vel_kmh.quantile(.9),
        rsrp_mediana_dbm=o.rsrp_serv_dbm.median(), rsrp_p5_dbm=o.rsrp_serv_dbm.quantile(.05),
        rsrp_bajo_m110_pct=round(100 * (o.rsrp_serv_dbm < -110).mean(), 1),
        rsrq_mediana_db=o.rsrq_serv_db.median(), sinr_mediana_db=o.sinr_db.median(),
        sinr_p5_db=o.sinr_db.quantile(.05), sinr_valido_pct=round(100 * o.sinr_db.notna().mean()),
        vecina_valida_pct=round(100 * o.rsrp_vec_dbm.notna().mean()),
        celdas_distintas=o.ecgi.nunique(), cambios=len(e),
        cambios_interfrec=int(e.interfrec.sum()) if len(e) else 0,
        cambios_con_datos=int(e.datos_activos_pm3s.sum()) if len(e) else 0,
        ping_pong=int(e.ping_pong.sum()) if len(e) else 0,
        ping_pong_pct=round(100 * e.ping_pong.mean(), 1) if len(e) else np.nan,
        cambios_por_min=round(len(e) / dur, 2),
        cambios_por_km=round(len(e) / dist_km, 1) if dist_km and dist_km > 0 else np.nan,
        permanencia_mediana_s=e.permanencia_previa_s.median() if len(e) else np.nan,
        margen_antes_p50_db=e.margen_antes_db.median() if len(e) else np.nan,
        margen_antes_p50_intra_db=intra.margen_antes_db.median() if len(intra) else np.nan,
        rsrp_antes_p50_dbm=e.rsrp_antes_dbm.median() if len(e) else np.nan,
    )
    return o.drop(columns=[]), e, tr, k


def propagacion_bitel(muestras_path, enb_path, caminando_curado):
    """Ajuste log-distancia RSRP = A + B*log10(d) en B66 con los eNB estimados."""
    enb = pd.read_csv(enb_path).set_index("enb")
    out = {}

    def ajuste(d_m, rsrp, nombre):
        x = np.log10(np.clip(d_m, 20, None)); y = np.asarray(rsrp, float)
        B, A = np.polyfit(x, y, 1); r = y - (A + B * x)
        out[nombre] = dict(N=int(len(y)), A_dbm=round(A, 2), B_db_por_dec=round(B, 2),
                           exponente_n=round(-B / 10, 3), sigma_db=round(float(r.std()), 2),
                           d_min_m=round(float(np.min(d_m))), d_max_m=round(float(np.max(d_m))))
        return r

    m = pd.read_csv(muestras_path)
    ajuste(m.d_estacion_m.values, m.rsrp.values, "okumura_b66_30oct")

    c = caminando_curado
    c = c[c.enb.isin(enb.index) & c.lat.notna() & (c.band == 2100) & c.rsrp_serv_dbm.notna()].copy()
    c["d_enb_m"] = hav(c.lat.values, c.lon.values, enb.loc[c.enb, "lat"].values, enb.loc[c.enb, "lon"].values)
    r = ajuste(c.d_enb_m.values, c.rsrp_serv_dbm.values, "caminando_bitel_b66_02nov")
    c["residuo_db"] = r

    # autocorrelacion del residuo vs distancia recorrida, por tramo de misma eNB
    c["cum_m"] = np.r_[0, np.cumsum(hav(c.lat.values[:-1], c.lon.values[:-1], c.lat.values[1:], c.lon.values[1:]))]
    seg = (c.enb != c.enb.shift()).cumsum()
    ac = {}
    for L in range(0, 105, 5):
        pares = []
        for _, g in c.groupby(seg):
            if len(g) < 30: continue
            cc, rv = g.cum_m.values, g.residuo_db.values
            j = np.searchsorted(cc, cc + L); ok = j < len(cc)
            pares.append(np.c_[rv[ok], rv[j[ok]]])
        P = np.vstack(pares)
        ac[L] = round(float(np.corrcoef(P[:, 0], P[:, 1])[0, 1]), 3)
    d_corr = next((L for L, v in ac.items() if v < np.exp(-1)), None)
    out["autocorr_residuo_vs_m"] = ac
    out["distancia_decorrelacion_m_1_e"] = d_corr

    # distancia al vecino mas cercano entre eNB estimados
    nn = []
    for i, a in enb.iterrows():
        nn.append(min(hav(a.lat, a.lon, b.lat, b.lon) for j, b in enb.iterrows() if j != i))
    out["enb_vecino_mas_cercano_m"] = dict(min=round(min(nn)), mediana=round(float(np.median(nn))), max=round(max(nn)))

    p = pd.read_csv(os.path.join(os.path.dirname(enb_path), "a10_paradas_distancia.csv"))
    out["hata_vs_medido_paradas"] = dict(N=len(p), error_medio_db=round(p.error_d_estacion.mean(), 2),
                                         error_std_db=round(p.error_d_estacion.std(), 2),
                                         nota="error = medido - Hata; positivo = Hata subestima el RSRP")
    out["nota"] = ("n ~ 2 es bajo para urbano: rango corto (50-670 m) y sin patron de antena por sector; "
                   "esa ganancia queda dentro de sigma. Posiciones de eNB estimadas con error mediano 12-60 m.")
    return out, c[["timestamp", "lat", "lon", "enb", "pci_serv", "rsrp_serv_dbm", "d_enb_m", "residuo_db"]]


def main():
    ap = argparse.ArgumentParser()
    aqui = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--crudos", default=os.path.join(aqui, "crudos"))
    ap.add_argument("--salida", default=os.path.join(aqui, "curados"))
    a = ap.parse_args()
    os.makedirs(os.path.join(a.salida, "recorridos"), exist_ok=True)

    todos, eventos, trazas, kpis = [], [], [], []
    curados = {}
    for nombre in RECORRIDOS:
        o, e, tr, k = curar(os.path.join(a.crudos, "gnettrack", nombre + ".csv"), nombre)
        o.to_csv(os.path.join(a.salida, "recorridos", nombre + ".csv"), index=False)
        curados[nombre] = o
        todos.append(o); eventos.append(e); trazas.append(tr); kpis.append(k)
        print(f"ok {nombre:20s} {len(o):5d} muestras  {len(e):3d} cambios  pp {k['ping_pong']}")

    pd.concat(todos).to_csv(os.path.join(a.salida, "drivetest_todo.csv"), index=False)
    pd.concat(eventos).to_csv(os.path.join(a.salida, "eventos_cambio_celda.csv"), index=False)
    pd.concat(trazas).to_csv(os.path.join(a.salida, "trazas_margen_ventanas.csv"), index=False)
    pd.DataFrame(kpis).to_csv(os.path.join(a.salida, "kpis_recorridos.csv"), index=False)

    cb = os.path.join(a.crudos, "cobertura_bitel")
    prop, dist = propagacion_bitel(os.path.join(cb, "bitel_b66_muestras_okumura.csv"),
                                   os.path.join(cb, "enb_bitel_estimados.csv"), curados["caminando_bitel"])
    with open(os.path.join(a.salida, "propagacion_bitel_b66.json"), "w") as f:
        json.dump(prop, f, indent=2, ensure_ascii=False)
    dist.to_csv(os.path.join(a.salida, "caminando_bitel_distancia_enb.csv"), index=False)
    print("ok propagacion:", {k: v for k, v in prop.items() if k.startswith(("okumura", "caminando"))})
    print("   decorrelacion (1/e):", prop["distancia_decorrelacion_m_1_e"], "m")


if __name__ == "__main__":
    main()
