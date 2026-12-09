/* Conecta el dashboard (app.js + datos.js, sin modificar) con el servidor de la demo.
   - barra de páginas de la demo (En vivo · Predictor · Arquitectura · Resultados) y estado del banco
   - pestañas con enlace propio: /dashboard#s-demo, #s-ctl, …
   - "Demo en vivo" = repositorio de corridas: lee /api/historial?formato=tabla (un resumen.json por corrida en runs/),
     se actualiza solo al terminar una corrida, y cada fila tiene replay, resumen.json y zip.
   - "Controlador MRO": decisión actual del servidor (/controlador) y botón para lanzarla en la demo. */
(() => {
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const coma = (x, d = 1) => x == null ? "–" : (+x).toFixed(d).replace(".", ",");
const EMB = D.hist;                    // copia embebida (respaldo si el servidor no responde)
let VIVO = false, CORRIENDO = null;

/* ---------- estilos propios ---------- */
document.head.insertAdjacentHTML("beforeend", `<style>
.paginas{display:flex;gap:4px;align-items:center;margin:10px 0 6px;font-size:12.5px;flex-wrap:wrap}
.paginas a{color:#C9D4EA;text-decoration:none;padding:3px 10px;border-radius:6px;border:1px solid #2B3D66}
.paginas a:hover{color:#fff;background:#1F2F55}.paginas a.act{background:#fff;color:var(--navy);font-weight:600;border-color:#fff}
.paginas .est{margin-left:auto;color:#9FB3D9;font-family:Consolas,monospace;font-size:12px}
.paginas .est b{color:#fff}.paginas .est .on{color:#F2C49B}
.vivo-aviso{background:var(--bluep);border:1px solid #C5D6F5;border-radius:10px;padding:10px 14px;margin:0 0 14px;color:var(--navy)}
.vivo-aviso.run{background:#FCEBDD;border-color:var(--warn)}
.vivo-aviso a{color:var(--blue);font-weight:600}
td.acc a{margin-right:8px;color:var(--blue);text-decoration:none;white-space:nowrap}td.acc a:hover{text-decoration:underline}
.mro{color:var(--orange);font-weight:700;font-size:11px;margin-left:4px}
#ctl-vivo table td,#ctl-vivo table th{padding:5px 8px}
#ctl-vivo tr.el td{background:#E3ECFB;font-weight:600}#ctl-vivo tr.df td{color:var(--muted);font-style:italic}
.btnp{display:inline-block;background:var(--blue);color:#fff;border:0;border-radius:8px;padding:8px 14px;font:inherit;font-weight:600;cursor:pointer;text-decoration:none;margin-top:10px}
.btnp.sec{background:#fff;color:var(--blue);border:1px solid var(--blue)}
</style>`);

/* ---------- barra de páginas + estado ---------- */
document.querySelector("header h1").insertAdjacentHTML("beforebegin",
  `<div class="paginas"><a href="/">En vivo</a><a href="/predictor">Predictor</a><a href="/arquitectura">Arquitectura</a>
   <a href="/dashboard" class="act">Resultados</a><span class="est" id="v-est">conectando…</span></div>`);

/* ---------- pestañas con enlace propio ---------- */
const show0 = show;
show = id => { show0(id); if (location.hash !== "#" + id) history.replaceState(null, "", "#" + id); };
const ids = TABS.map(t => t[0]);
if (ids.includes(location.hash.slice(1))) show(location.hash.slice(1));
addEventListener("hashchange", () => { const h = location.hash.slice(1); if (ids.includes(h)) show0(h); });

/* ---------- historial desde el servidor ---------- */
async function cargarHist() {
  try {
    const r = await fetch("/api/historial?formato=tabla");
    if (!r.ok) throw 0;
    D.hist = (await r.json()).map(h => ({...h, origen: h.origen || "manual"}));
    VIVO = true;
  } catch (e) { D.hist = EMB; VIVO = false; }
  actualizarResumen();
}

function actualizarResumen() {           // tile de "Resumen" que depende de corridas del controlador
  const ctl = D.hist.filter(h => h.origen == "controlador" && h.carga == "media" && h.p_sellada != null && h.nota != "cancelada");
  document.querySelectorAll("#tiles .tile").forEach(t => {
    if (/controlador en vivo/.test(t.querySelector(".l")?.textContent || ""))
      t.querySelector(".n").textContent = ctl.filter(h => h.ho > 0).length + " / " + ctl.length;
  });
}

async function estado() {
  try {
    const e = await (await fetch("/api/estado")).json();
    const antes = CORRIENDO;
    CORRIENDO = e.corriendo ? e.run : null;
    $("v-est").innerHTML = (CORRIENDO ? `<span class="on">● corrida ${esc(CORRIENDO)} en curso</span>` : "banco libre")
      + ` · Open5GS <b>${esc(e.open5gs)}</b> · RAM ${coma((e.ram_mb || 0) / 1024)} GB · ${e.temp_c == null ? "–" : Math.round(e.temp_c)} °C`;
    if (antes !== null && antes !== CORRIENDO) {          // terminó una corrida: refrescar el repositorio
      await cargarHist();
      if (built["s-demo"]) BUILD["s-demo"]();
    } else if (built["s-demo"]) pintarAviso();
  } catch (e) { $("v-est").textContent = "sin servidor (datos embebidos)"; }
}

/* ---------- pestaña Demo en vivo = repositorio de corridas ---------- */
function pintarAviso() {
  const a = $("v-aviso"); if (!a) return;
  a.className = "vivo-aviso" + (CORRIENDO ? " run" : "");
  a.innerHTML = CORRIENDO
    ? `● Corrida <b>${esc(CORRIENDO)}</b> en curso: <a href="/">verla en vivo</a>. Esta tabla se actualiza sola cuando termine.`
    : VIVO ? `Repositorio de corridas del servidor: <b>${D.hist.length}</b> en <code>demo_vivo/runs/</code>. Cada fila tiene replay, resumen y la carpeta completa en zip. <a href="/">Lanzar una corrida nueva</a>.`
           : `Servidor no disponible: se muestran las ${EMB.length} corridas embebidas en el dashboard.`;
}

const demoOrig = BUILD["s-demo"];
BUILD["s-demo"] = () => {
  const sec = $("s-demo");
  if (!$("v-aviso")) sec.querySelector(".lead").insertAdjacentHTML("afterend", '<div id="v-aviso" class="vivo-aviso"></div>');
  demoOrig();                                        // gráficos y tabla originales sobre D.hist ya actualizado
  pintarAviso();
  // tiles con textos calculados (el original trae fechas y fallos fijos)
  const H = D.hist.filter(h => h.nota != "cancelada" && h.p_sellada != null);
  const fal = H.filter(h => h.acierto == 0), cal = H.filter(h => h.califica === true || h.califica == 1);
  const def = H.filter(h => h.carga == "media" && h.a3_db == 3 && h.ttt_ms == 480), pol = H.filter(h => h.carga == "media" && h.ttt_ms == 128);
  const ctl = pol.filter(h => h.origen == "controlador");
  const f0 = H[0]?.inicio_local?.slice(0, 5), f1 = H.at(-1)?.inicio_local?.slice(0, 5);
  $("demo-tiles").innerHTML = [
    [H.length, "corridas completas", `${f0 || "–"} al ${f1 || "–"} · banco srsRAN · ${D.hist.length - H.length} canceladas`],
    [(H.length - fal.length) + " / " + H.length, "predicciones selladas acertadas",
      fal.length ? `fallos: ${fal.map(h => h.run.slice(4, 8).replace(/(..)(..)/, "$2/$1")).filter((v, i, a) => a.indexOf(v) === i).join(", ")} · las que califican: ${cal.filter(h => h.acierto == 1).length} / ${cal.length}` : "sin fallos"],
    [def.filter(h => h.ho > 0).length + " / " + def.length, "default 3/0/480 con carga media", "corridas con handover"],
    [pol.filter(h => h.ho > 0).length + " / " + pol.length, "TTT 128 ms con carga media", `incluye ${ctl.filter(h => h.ho > 0).length}/${ctl.length} del controlador`]]
    .map(t => `<div class="tile"><div class="n">${t[0]}</div><div class="l">${t[1]}</div><div class="s">${t[2]}</div></div>`).join("");
  // tabla: misma que la original + columna de acciones y filtro "califica"
  const ctlBox = $("h-carga").parentNode.parentNode;
  if (!$("h-cal")) ctlBox.insertAdjacentHTML("beforeend",
    '<label>Califica<select id="h-cal"><option value="">todas</option><option value="1">solo las que califican</option></select></label>'
    + '<button class="btnp sec" id="h-csv" style="margin:0" title="todas las columnas de historial_corridas.csv, solo las filas del filtro">⬇ Exportar CSV (<span id="h-n">0</span>)</button>');
  const filtradas = () => {
    const c = $("h-carga").value, o = $("h-org").value, k = $("h-cal").value;
    return D.hist.filter(h => (!c || h.carga == c) && (!o || h.origen == o) && (!k || h.califica === true || h.califica == 1));
  };
  $("h-csv").onclick = () => {
    const F = filtradas(); if (!F.length) return;
    const cols = Object.keys(F[0]);
    const cel = v => v == null ? "" : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v);
    const csv = "﻿" + [cols.join(","), ...F.map(h => cols.map(k => cel(h[k])).join(","))].join("\n") + "\n";
    const f = [$("h-carga").value, $("h-org").value, $("h-cal").value && "califican"].filter(Boolean).join("_");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], {type: "text/csv;charset=utf-8"}));
    a.download = `G11_corridas${f ? "_" + f : ""}_${new Date().toLocaleDateString("sv").replace(/-/g, "")}.csv`;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
  const draw = () => {
    const R = filtradas().slice().reverse();
    $("h-n").textContent = R.length;
    $("h-tab").innerHTML = '<tr><th>Run</th><th>Inicio</th><th>A3/hys/TTT</th><th>Carga</th><th class="num">P sellada</th><th class="num">RRC ms</th><th class="num">HO</th><th>Clase MRO</th><th>¿Acertó?</th><th>Origen</th><th>Evidencia</th></tr>'
      + R.map(h => {
        const cl = (h.clase_mro || "").split(":")[0].trim(), kk = cl == "sin handover" ? "sin" : cl;
        const ok = h.nota != "cancelada" && VIVO;
        return `<tr><td>${esc(h.run)}</td><td>${esc(h.inicio_local || "")}</td><td>${h.a3_db}/${h.hys_db}/${h.ttt_ms}</td><td>${esc(h.carga)}</td>`
          + `<td class="num">${h.p_sellada != null ? pc0(h.p_sellada) : "–"}</td><td class="num">${fmt(h.rrc_sellado_ms)}</td><td class="num">${h.ho ?? "–"}</td>`
          + `<td>${cl ? `<span class="chip c-${kk}" title="${esc(h.clase_mro)}">${esc(h.clase_mro.length > 34 ? cl + " · " + (h.clase_mro.split(":")[1] || "").trim() : h.clase_mro)}</span>` : esc(h.nota || "")}</td>`
          + `<td>${h.acierto == 1 ? "✓ sí" : h.acierto == 0 ? "✗ no" : "–"}${h.califica === false ? ' <span title="no califica" style="color:var(--muted)">(nc)</span>' : ""}</td>`
          + `<td>${esc(h.origen)}${h.origen == "controlador" ? `<span class="mro" title="RRC usado ${esc(h.rrc_decision_ms)} ms · corrida origen ${esc(h.run_origen)}">MRO</span>` : ""}</td>`
          + `<td class="acc">${VIVO ? `<a href="/replay?run=${h.run}&vel=4" target="_blank">▶ replay</a>` : ""}${ok ? `<a href="/api/resumen?run=${h.run}" target="_blank">json</a><a href="/api/descargar?run=${h.run}">zip</a>` : ""}</td></tr>`;
      }).join("");
  };
  $("h-carga").onchange = draw; $("h-org").onchange = draw; $("h-cal").onchange = draw; draw();
  sec.querySelector(".card:last-child .ev").textContent = VIVO ? "demo_vivo/runs/*/resumen.json (en vivo, /api/historial?formato=tabla)" : "datos embebidos del dashboard";
};

/* ---------- pestaña Controlador MRO: decisión actual del servidor ---------- */
const ctlOrig = BUILD["s-ctl"];
BUILD["s-ctl"] = () => {
  ctlOrig();
  const sec = $("s-ctl");
  if ($("ctl-vivo")) return;
  sec.querySelector(".lead")?.insertAdjacentHTML("afterend", `<div class="card" id="ctl-vivo" style="margin-bottom:16px">
    <h3>Decisión actual del controlador · servidor de la demo</h3>
    <p class="sub">Mide el RRC de la última corrida con esa carga → predice P(correcto) con el modelo ml2 → elige entre las 32 configuraciones que el banco puede lanzar.</p>
    <div class="ctl"><span class="seg" id="cv-carga"><button data-c="ninguna">Sin carga</button><button data-c="media" class="on">Carga media</button><button data-c="alta">Carga alta</button></span></div>
    <div id="cv-cuerpo">consultando…</div></div>`);
  const pedir = async c => {
    document.querySelectorAll("#cv-carga button").forEach(b => b.classList.toggle("on", b.dataset.c == c));
    $("cv-cuerpo").innerHTML = '<p class="sub">consultando al controlador…</p>';
    try {
      const r = await fetch(`/controlador?carga=${c}&vel=medio`), d = await r.json();
      if (!r.ok) throw d.error;
      const el = d.elegida, igual = f => f.a3_db == el.a3_db && f.hys_db == el.hys_db && f.ttt_ms == el.ttt_ms;
      const fil = (f, cls, et) => `<tr class="${cls}"><td>${et}</td><td class="num">${coma(f.a3_db)}</td><td class="num">${coma(f.hys_db)}</td><td class="num">${f.ttt_ms}</td><td class="num">${coma(f.umbral_db)}</td><td class="num">${coma(f.p_correcto * 100)} %</td><td class="num">${f.p_gemelo != null ? coma(f.p_gemelo * 100, 0) + " %" : "–"}</td></tr>`;
      const ef = (+d.rrc_usado_ms * el.ttt_ms / 1000), ed = (+d.rrc_usado_ms * d.default_srsran.ttt_ms / 1000);
      $("cv-cuerpo").innerHTML = `<div class="grid g2"><div>
        <table><tr><th>#</th><th class="num">A3 dB</th><th class="num">hys dB</th><th class="num">TTT ms</th><th class="num">umbral</th><th class="num">P(correcto)</th><th class="num">gemelo</th></tr>
        ${d.top5.map((f, i) => fil(f, igual(f) ? "el" : "", i + 1)).join("")}${fil(d.default_srsran, "df", "default")}</table></div>
        <div><div class="tile"><div class="n">${coma(el.a3_db, 0)} / ${coma(el.hys_db, 0)} / ${el.ttt_ms}</div><div class="l">configuración elegida (A3 / hys / TTT)</div>
          <div class="s">P(correcto) ${coma(el.p_correcto * 100)} % frente a ${coma(d.default_srsran.p_correcto * 100)} % del default 3/0/480</div></div>
        <div class="note" style="margin-top:10px">RRC medido: <b>${coma(d.rrc_usado_ms)} ms</b> (corrida <a href="/replay?run=${esc(d.run_origen)}&vel=4" target="_blank">${esc(d.run_origen)}</a>).
          TTT efectivo: elegida ${coma(ef, 2)} s · default ${coma(ed, 2)} s (corte del modelo ≈ 6,7 s).</div>
        ${d.mejor_280 && !d.mejor_280.lanzable ? `<div class="note">En la rejilla de 280 prefiere ${coma(d.mejor_280.a3_db)}/${coma(d.mejor_280.hys_db)}/${d.mejor_280.ttt_ms}, que el banco no puede lanzar.</div>` : ""}
        <a class="btnp" href="/?ctrl=${c}">▶ Lanzar esta decisión en la demo</a>
        <a class="btnp sec" href="#s-demo">Ver corridas del controlador</a></div></div>
        <div class="ev">demo_vivo/servidor.py (decidir) · 4_controlador_mro/agente.py · ml2/modelo_ml2_mro.joblib</div>`;
    } catch (e) { $("cv-cuerpo").innerHTML = `<p class="sub">⚠ ${esc(typeof e == "string" ? e : "sin conexión con el servidor")}</p>`; }
  };
  $("cv-carga").onclick = e => { if (e.target.dataset.c) pedir(e.target.dataset.c); };
  pedir("media");
};

/* ---------- arranque ---------- */
cargarHist().then(() => { if (built["s-demo"]) BUILD["s-demo"](); });
estado(); setInterval(estado, 10000);
})();
