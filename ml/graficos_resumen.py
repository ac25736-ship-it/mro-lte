"""Grupo 11 · Figuras resumen del proyecto (las 7 PNG de docs/img/0*_*.png).

No recalcula nada: las cifras están transcritas a mano de los README de resultados
(controlador/README.md, controlador/validacion_banco/fase4b/README.md, gemelo/README.md,
ml/ml2/README.md, data/nativo_intra/RESULTADO.md). Si cambia un resultado, hay que
actualizar el número aquí y volver a generar.

Uso:  python3 ml/graficos_resumen.py docs/img      (requiere matplotlib)
"""
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, sys, os
out=sys.argv[1]; os.makedirs(out,exist_ok=True)
S="#fcfcfb"; T1="#0b0b0b"; T2="#52514e"; GR="#e4e3df"
B,O,A,GRY="#2a78d6","#eb6834","#1baf7a","#9a9993"
plt.rcParams.update({"font.size":13,"axes.facecolor":S,"figure.facecolor":S,"axes.edgecolor":GR,
 "axes.labelcolor":T2,"xtick.color":T2,"ytick.color":T2,"axes.spines.top":False,"axes.spines.right":False,
 "axes.grid":True,"grid.color":GR,"axes.axisbelow":True,"axes.titlecolor":T1,"axes.titlesize":15,"axes.titleweight":"bold"})
def bars(ax,cats,series,cols,names,fmt="{:.0f} %"):
    n=len(series); w=0.8/n
    for i,(vals,c,nm) in enumerate(zip(series,cols,names)):
        xs=[j+(i-(n-1)/2)*w for j in range(len(cats))]
        r=ax.bar(xs,vals,w*0.92,color=c,label=nm)
        for x,v in zip(xs,vals): ax.text(x,v+1,fmt.format(v),ha="center",va="bottom",fontsize=11,color=T1)
    ax.set_xticks(range(len(cats))); ax.set_xticklabels(cats); ax.grid(axis="x",visible=False)
def save(f,name): f.tight_layout(); f.savefig(f"{out}/{name}",dpi=200); plt.close(f)

# 1 Agente fase4b
f,ax=plt.subplots(figsize=(10,5.6))
bars(ax,["Correcto\n(27 contextos)","Correcto con\ncarga alta (49 ms)","Algún HO\ncon carga"],
 [[37,0,28],[52,22,56],[56,33,67]],[GRY,B,O],["srsRAN por defecto 3/0/480","Mejor fija 1/2/128","Agente MRO"])
ax.set_ylim(0,80); ax.set_ylabel("% de contextos"); ax.legend(frameon=False,loc="upper left")
ax.set_title("Agente MRO en srsRAN real · 72 corridas (fase 4 B)"); save(f,"01_agente_srsran_fase4b.png")

# 2 Agente gemelo
f,ax=plt.subplots(figsize=(10,5.2))
names=["srsRAN 3/0/480","Mejor fija 1/2/128","Agente MRO","Oráculo"]; vals=[0.35,0.55,0.64,0.73]
ax.barh(names,vals,color=[GRY,B,O,"#c3c2b7"],height=0.6)
for i,v in enumerate(vals): ax.text(v+0.01,i,f"{v:.2f}",va="center",color=T1)
ax.invert_yaxis(); ax.set_xlim(0,0.85); ax.set_xlabel("P(correcto) media"); ax.grid(axis="y",visible=False)
ax.set_title("Agente en el gemelo · 150 contextos"); save(f,"02_agente_gemelo.png")

# 3 Gemelo validacion
f,ax=plt.subplots(figsize=(10,5.6))
cats=["Nativo + VM\nrampa limpia (153)","VM con carga\nmedida (345)","Todas VM\n(411)","srsRAN traza\n(20)","srsRAN banco\n+ carga (72)"]
vals=[100,95.1,91.5,100,90]
ax.bar(range(5),vals,0.6,color=B)
for i,v in enumerate(vals): ax.text(i,v+0.5,f"{v:g} %",ha="center",color=T1)
ax.set_xticks(range(5)); ax.set_xticklabels(cats,fontsize=11); ax.set_ylim(60,105); ax.grid(axis="x",visible=False)
ax.set_ylabel("Acuerdo ¿hubo HO? (%)"); ax.set_title("Gemelo digital vs corridas reales"); save(f,"03_gemelo_validacion.png")

# 4 ml2 generalizacion
f,ax=plt.subplots(figsize=(10,5.6))
bars(ax,["¿Hubo HO?\nCV 411 reales","¿Hubo HO?\nfuente VM fuera","Clase MRO (bal.)\nCV por grupos","Clase MRO (bal.)\nfuente fuera"],
 [[90.8,84.2,88.2,70.7],[91.1,90.5,90.3,88.6]],[GRY,B],["Solo reales","Reales + gemelo (α = 0,25)"],fmt="{:.1f}")
ax.set_ylim(50,108); ax.set_yticks(range(50,101,10)); ax.set_ylabel("Accuracy (%)"); ax.legend(frameon=False,loc="upper center",ncol=2)
ax.set_title("Reentrenamiento: el gemelo mejora la generalización"); save(f,"04_ml2_generalizacion.png")

# 5 importancias
f,ax=plt.subplots(figsize=(9,4.2))
n=["TTT efectivo","Periodo RRC","Racha sobre umbral","Resto"]; v=[0.38,0.25,0.11,0.26]
ax.barh(n,v,color=[B,B,B,GRY],height=0.6); ax.invert_yaxis(); ax.grid(axis="y",visible=False)
for i,x in enumerate(v): ax.text(x+0.005,i,f"{x:.2f}",va="center",color=T1)
ax.set_xlim(0,0.45); ax.set_xlabel("Importancia (Random Forest)"); ax.set_title("Lo que decide el HO: TTT × periodo RRC"); save(f,"05_importancias.png")

# 6 retraso vecina
f,ax=plt.subplots(figsize=(9,5))
rrc=[1,19,24,49]; lo=[0.7,3,6.5,8]; hi=[0.7,6.5,6.5,10.5]
for x,a,b in zip(rrc,lo,hi):
    ax.plot([x,x],[a,b],color=O,lw=3,solid_capstyle="round"); ax.plot([x],[(a+b)/2],"o",color=O,ms=9,mec=S,mew=2)
    ax.text(x+1.2,(a+b)/2,f"{a:g}–{b:g} s" if a!=b else f"{a:g} s",va="center",color=T1,fontsize=11)
ax.set_xlabel("Periodo RRC del UE (ms)"); ax.set_ylabel("Retraso hasta condición A3 (s)"); ax.set_xlim(-2,60); ax.set_ylim(0,12)
ax.set_title("Hallazgo: bajo carga el UE mide la vecina mucho más lento"); save(f,"06_retraso_vecina.png")

# 7 duracion HO
f,ax=plt.subplots(figsize=(9,4.2))
n=["Nativo intra","Nativo S1","VM intra","VM S1"]; v=[60,59,218,360]
ax.barh(n,v,color=[B,B,GRY,GRY],height=0.6); ax.invert_yaxis(); ax.grid(axis="y",visible=False)
for i,x in enumerate(v): ax.text(x+5,i,f"{x} ms",va="center",color=T1)
ax.set_xlim(0,420); ax.set_xlabel("Duración del HO (ms)"); ax.set_title("Duración del handover: nativo vs VM"); save(f,"07_duracion_ho.png")
