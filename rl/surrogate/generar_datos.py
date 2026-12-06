"""
Genera datos con el DES rápido (sim_fast) para entrenar redes que pronostican el simulador.

Conjuntos (semillas disjuntas de prueba 500 000+):
  mlp_train : configuraciones fijas ENTERAS fuera y dentro del catálogo
              (1ra 8..14, eco 41..59; control = 56-1ra, lab = 75-eco), semillas 0..
  gru_train : políticas semana a semana sobre el catálogo (aleatoria uniforme,
              aleatoria "pegajosa" y fija al azar), semillas 2000..
  val_fija  : las 28 acciones del catálogo fijas, semillas de validación 10000..10019
  val_unif / val_peg : aleatoria uniforme / pegajosa, semillas de validación 10000..10099
Cada año guarda obs (52×20), palancas (52×4), recompensas (52) y L.
"""
import os, sys, time
import numpy as np
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _palancas(a):
    from catalogo import CATALOGO
    c = CATALOGO[a]
    return [c["first"], c["control"], c["eco"], c["lab"]]


def correr(args):
    tipo, seed, extra = args
    from entorno import rollout
    from catalogo import N_ACCIONES, SURG_FIJO
    rng = np.random.default_rng(seed * 7 + 13)
    if tipo == "conf":                      # configuración fija entera (puede estar fuera del catálogo)
        f, e = extra
        ov = {"fixed_weekly_capacity": f, "fixed_post_control_capacity": 56 - f,
              "ugd_us_per_week": e // 2, "mat_us_per_week": e - e // 2,
              "mat_lab_per_week": 75 - e, "surg_throughput_per_week": SURG_FIJO}
        tr = rollout(lambda o: 0, seed, cfg_overrides=ov, aplicar_acciones=False)
        pal = np.tile([f, 56 - f, e, 75 - e], (52, 1))
    else:
        if tipo == "fija":
            a0 = int(extra); pol = lambda o: a0
        elif tipo == "unif":
            pol = lambda o: int(rng.integers(N_ACCIONES))
        elif tipo == "peg":                 # cambia de acción con prob. 0,15 cada semana
            st = {"a": int(rng.integers(N_ACCIONES))}
            def pol(o):
                if rng.random() < 0.15:
                    st["a"] = int(rng.integers(N_ACCIONES))
                return st["a"]
        tr = rollout(pol, seed)
        pal = np.array([_palancas(a) for a in tr["actions"]])
    return {"tipo": tipo, "seed": seed, "obs": tr["obs"], "pal": pal.astype(np.float32),
            "r": tr["rewards"], "L": tr["kpis"]["L"]}


def tareas(nombre):
    if nombre == "mlp_train":
        confs = [(f, e) for f in range(8, 15) for e in range(41, 60)]   # 133 configuraciones
        return [("conf", 0 + i * len(confs) + j, c) for i in range(10) for j, c in enumerate(confs)]
    if nombre == "gru_train":
        out = []
        for i in range(1500):
            s = 2000 + i
            t = ("unif", "peg", "fija")[i % 3]
            out.append((t, s, int(np.random.default_rng(s).integers(28)) if t == "fija" else None))
        return out
    if nombre == "val_fija":
        return [("fija", s, a) for a in range(28) for s in range(10000, 10020)]
    if nombre == "val_unif":
        return [("unif", s, None) for s in range(10000, 10100)]
    if nombre == "val_peg":
        return [("peg", s, None) for s in range(10000, 10100)]
    raise ValueError(nombre)


def guardar(nombre, res, carpeta):
    np.savez_compressed(os.path.join(carpeta, f"{nombre}.npz"),
                        tipo=np.array([r["tipo"] for r in res]), seed=np.array([r["seed"] for r in res]),
                        obs=np.stack([r["obs"] for r in res]), pal=np.stack([r["pal"] for r in res]),
                        r=np.stack([r["r"] for r in res]), L=np.array([r["L"] for r in res]))


if __name__ == "__main__":
    carpeta = sys.argv[1]
    os.makedirs(carpeta, exist_ok=True)
    for nombre in sys.argv[2:]:
        if os.path.exists(os.path.join(carpeta, f"{nombre}.npz")):
            continue
        tk = tareas(nombre); t0 = time.time()
        with ProcessPoolExecutor(os.cpu_count()) as ex:
            res = []
            for i, r in enumerate(ex.map(correr, tk, chunksize=4)):
                res.append(r)
                if i % 100 == 0:
                    print(nombre, i, len(tk), f"{time.time()-t0:.0f}s", flush=True)
        guardar(nombre, res, carpeta)
        print(nombre, "listo", f"{time.time()-t0:.0f}s", flush=True)
