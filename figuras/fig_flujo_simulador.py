import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

fig, ax = plt.subplots(figsize=(13, 15))
ax.set_xlim(0, 13); ax.set_ylim(0, 15); ax.axis("off")

NEUTRO = "#E8ECF1"; DEC = "#CFE3F7"; FIJO = "#E6E2D8"; SALIDA = "#F6D9D5"; FIN = "#D8EBD5"
EDGE = "#44546A"

def box(x, y, w, h, text, fc, fs=9.5, bold=False):
    ax.add_patch(FancyBboxPatch((x - w/2, y - h/2), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec=EDGE, lw=1.1))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", wrap=True)

def arrow(p, q, style="-|>", ls="-", rad=0.0, color=EDGE):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=13, lw=1.1, ls=ls, color=color,
                                 connectionstyle=f"arc3,rad={rad}"))

def label(x, y, t, fs=8.5, color="#333333", ha="center"):
    ax.text(x, y, t, fontsize=fs, color=color, ha=ha, va="center", style="italic")

# Fila 0: entradas
box(5.4, 14.2, 3.3, 0.9, "Llegadas nuevas\nNegBin ≈ 3,57 pacientes/día\n(rechazo APS)", NEUTRO)
box(9.3, 14.2, 3.3, 0.9, "Lista inicial sembrada\n388 pacientes con espera previa", NEUTRO)
# Fila 1
box(6.5, 12.8, 5.6, 0.9, "Reconversión → revisión de matrona → ajuste local\n(agentes UGD y matronas: recursos)", DEC)
arrow((5.4, 13.75), (5.6, 13.25)); arrow((9.3, 13.75), (7.6, 13.25))
# Fila 2
box(6.5, 11.4, 5.6, 0.9, "Cola de primera consulta (alta / media prioridad)", NEUTRO, bold=True)
arrow((6.5, 12.35), (6.5, 11.85))
box(11.4, 11.4, 2.6, 1.0, "No contactable\n(tasa 3): se reintenta;\nsale tras varios intentos", SALIDA, fs=8.5)
arrow((9.3, 11.4), (10.1, 11.4)); label(9.7, 11.65, "agente llama")
# Ruta con exámenes antes de la primera consulta (special_dx_share = 0,20)
box(1.9, 11.4, 3.2, 1.2, "20 %: exámenes ANTES\nde la primera consulta\n(eco + lab con matrona)\nluego agenda 1ª consulta", DEC, fs=8.3)
arrow((3.7, 12.8), (2.4, 12.0), rad=0.0)
arrow((1.9, 10.8), (3.7, 10.1), rad=0.0)
label(1.9, 10.35, "tras la consulta\nva a cirugía", fs=8)
# Fila 3
box(6.5, 10.0, 5.6, 0.9, "Agendamiento en cupo publicado\nhoras de especialista · días de publicación", DEC)
arrow((6.5, 10.95), (6.5, 10.45))
# Fila 4
box(6.5, 8.6, 5.6, 0.9, "Día de la cita", NEUTRO, bold=True)
arrow((6.5, 9.55), (6.5, 9.05))
box(11.4, 8.6, 2.6, 1.1, "Cupo sin usar · CNU ·\nbloqueo (tasas 1 y 2)\n→ vuelve a la cola", SALIDA, fs=8.5)
arrow((9.3, 8.6), (10.1, 8.6))
arrow((10.6, 9.15), (9.3, 11.15), rad=0.0, ls="--")
label(11.9, 10.0, "reagenda tras\npróxima publicación", fs=8)
# Fila 5
box(6.5, 7.2, 5.6, 0.9, "Primera consulta atendida  (cuenta como atención)", FIN, bold=True)
arrow((6.5, 8.15), (6.5, 7.65))

# Fila 6: ramas
arrow((6.5, 6.75), (2.6, 6.15)); arrow((6.5, 6.75), (6.5, 6.15)); arrow((6.5, 6.75), (10.4, 6.15))
box(2.6, 5.7, 3.5, 0.9, "CONTROL  (67 %)", NEUTRO, bold=True)
box(6.5, 5.7, 3.5, 0.9, "PRE-QUIRÚRGICO  (5 %)", NEUTRO, bold=True)
box(10.4, 5.7, 3.5, 0.9, "CIRUGÍA  (resto + los 20 %\ncon exámenes previos)", NEUTRO, bold=True)

box(2.6, 4.2, 3.5, 1.9, "Ecografía y laboratorio\n(matrona o UGD)\ncupos de eco y lab\n↓\nConsulta de control\nhoras de control post · tasa 4", DEC, fs=8.8)
box(6.5, 4.2, 3.5, 1.9, "Selección semanal\n↓\nRevisión de matrona\n↓\npasa a ruta quirúrgica", DEC, fs=8.8)
box(10.4, 4.2, 3.5, 1.9, "Revisión + eco + lab\n(alterado: tratamiento\no anestesista 21–30 d)", DEC, fs=8.8)
for x in (2.6, 6.5, 10.4): arrow((x, 5.25), (x, 5.15))
arrow((7.5, 3.25), (8.65, 2.5))

box(10.4, 2.3, 3.5, 1.1, "Espera CRS 60–90 días\n+ cupos de cirugía fijos (20/semana)\nNO son variables de decisión", FIJO, fs=8.8)
arrow((10.4, 3.25), (10.4, 2.85))
box(10.4, 0.9, 3.5, 0.9, "Becado post-op → control a 30 días", FIJO, fs=8.8)
arrow((10.4, 1.75), (10.4, 1.35))

box(2.6, 2.3, 3.5, 1.1, "Alta, o seguimiento mensual\nsi endometriosis (10 % alta directa)", NEUTRO, fs=8.8)
arrow((2.6, 3.25), (2.6, 2.85))

# Cierre
box(5.2, 0.9, 5.4, 1.0, "Fin del circuito → se registra el ATS\n(abandonos también cuentan; los que siguen\nesperando al día 364 no entran)", FIN, fs=9, bold=True)
arrow((2.6, 1.75), (3.9, 1.3), rad=0.0)
arrow((8.65, 0.9), (7.9, 0.9))

# Leyenda
for i, (c, t) in enumerate([(DEC, "recursos que se optimizan"), (FIJO, "tiempos fijos"),
                            (SALIDA, "pérdida o repetición"), (NEUTRO, "proceso")]):
    ax.add_patch(FancyBboxPatch((0.2, 14.6 - i*0.5), 0.45, 0.3, boxstyle="round,pad=0.01", fc=c, ec=EDGE, lw=0.8))
    ax.text(0.8, 14.75 - i*0.5, t, fontsize=8.5, va="center")

ax.set_title("Modelo de simulación del circuito CMI, CRS Cordillera", fontsize=13, fontweight="bold", pad=6)
plt.savefig("figuras/fig_flujo_simulador.png", dpi=170, bbox_inches="tight", facecolor="white")
