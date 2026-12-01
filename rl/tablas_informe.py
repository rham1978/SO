"""
Escribe las tablas de resultados del informe (CSV) a partir de los JSON guardados (no simula nada).

  tabla6_principal.csv   Tabla 6: corrida principal, 30 semillas de prueba
  tabla7_2M.csv          Tabla 7: corrida de 2 M pasos, 100 semillas de prueba
  tablaB1_hiperparametros.csv  Anexo B: búsqueda de hiperparámetros

Uso: python tablas_informe.py --completa resultados/completa --larga resultados/larga_2M --out tablas
"""
import argparse, csv, glob, json, os

FILAS = [("SMAC-SK (mismo presupuesto)", "smac_sk"), ("Mejor fija", "mejor_fija"),
         ("REINFORCE (5 inic.)", "reinforce (prom. 5 inic.)"), ("DDQN (5 inic.)", "ddqn (prom. 5 inic.)"),
         ("PPO (5 inic.)", "ppo (prom. 5 inic.)"), ("Aleatoria", "aleatoria"), ("Operación actual", "base")]
IND = [("tts_full_days_mean", "TTS_dias"), ("tts_first_days_mean", "espera_1ra_dias"),
       ("total_atenciones", "atenciones_anio"), ("en_sistema_final", "en_sistema_al_cierre")]


def media_politica(final, clave, ind):
    """Media de un indicador; en los agentes, promedio de sus 5 inicializaciones."""
    t = final["tabla"]
    if clave in t and ind in t[clave]:
        return t[clave][ind]["media"]
    base = clave.split(" ")[0]
    ks = [k for k in t if k.startswith(base + "_s")]
    return sum(t[k][ind]["media"] for k in ks) / len(ks)


def tabla(final, path):
    t = final["tabla"]
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["politica", "L", "dL_vs_mejor_fija", "ic95", "p_wilcoxon"] + [n for _, n in IND])
        for nombre, k in FILAS:
            dp = t[k].get("dif_pareada_L_vs_mejor_fija") if k != "mejor_fija" else None
            fila = [nombre, round(media_politica(final, k, "L"), 1)]
            fila += [round(dp["media"], 1), round(dp["ic95"], 1), float(f"{dp['wilcoxon_p']:.2g}")] if dp else ["", "", ""]
            fila += [round(media_politica(final, k, i), 1) for i, _ in IND]
            w.writerow(fila)
    print("escrito", path)


def tabla_hp(completa, path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["agente", "config", "hiperparametros", "L_val_por_punto_de_control", "mejor_L_val"])
        for d in sorted(glob.glob(os.path.join(completa, "hp", "*", "curva.json"))):
            c = json.load(open(d)); cfg = c["config"]
            hp = {k: cfg[k] for k in ("lr", "beta_ent", "clip", "obj_cada") if k in cfg and not (cfg["metodo"] == "ppo" and k == "beta_ent")}
            L = [round(x["L_val"], 1) for x in c["curva"]]
            w.writerow([cfg["metodo"], os.path.basename(os.path.dirname(d)), json.dumps(hp), " / ".join(map(str, L)), min(L)])
    print("escrito", path, "| elegidos:", json.load(open(os.path.join(completa, "hp_elegidos.json"))))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--completa", default="resultados/completa")
    ap.add_argument("--larga", default="resultados/larga_2M")
    ap.add_argument("--out", default="tablas")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tabla(json.load(open(os.path.join(a.completa, "prueba", "final.json"))), os.path.join(a.out, "tabla6_principal.csv"))
    if os.path.exists(os.path.join(a.larga, "prueba", "final.json")):
        tabla(json.load(open(os.path.join(a.larga, "prueba", "final.json"))), os.path.join(a.out, "tabla7_2M.csv"))
    tabla_hp(a.completa, os.path.join(a.out, "tablaB1_hiperparametros.csv"))
