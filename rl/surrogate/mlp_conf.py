"""
MLP metamodelo: configuración anual fija (1ra, eco) -> distribución de L (media y varianza).

Ensamble de 5 MLP 2x64 con salida gaussiana (media, log-varianza), pérdida NLL.
Entrena con configuraciones enteras FUERA del catálogo (105 configs x 10 semillas de
entrenamiento) y se prueba en las 28 acciones del catálogo (no vistas) con las 100
semillas de validación de la entrega (referencias.json, tamizaje).
Referencia: regresión cuadrática (polinomio grado 2) con varianza constante.
"""
import json, os, sys
import numpy as np
import torch, torch.nn as nn
from scipy import stats

torch.set_num_threads(1)
DATOS, REF, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)

d = np.load(os.path.join(DATOS, "mlp_train.npz"))
X = d["pal"][:, 0, [0, 2]].astype(np.float64)        # (1ra, eco)
y = d["L"].astype(np.float64)
cat_f, cat_e = {8, 10, 12, 14}, set(range(41, 60, 3))
en_cat = np.array([(f in cat_f) and (e in cat_e) for f, e in X])
Xtr, ytr = X[~en_cat], y[~en_cat]

ref = json.load(open(REF))
catalogo = ref["catalogo"]
Xte = np.array([[c["first"], c["eco"]] for c in catalogo], float)
Lte = [np.array([r["L"] for r in ref["tamizaje"][str(a)]]) for a in range(28)]
mu_true = np.array([l.mean() for l in Lte]); sd_true = np.array([l.std(ddof=1) for l in Lte])

xm, xs = Xtr.mean(0), Xtr.std(0); ym, ys = ytr.mean(), ytr.std()
nx = lambda x: torch.tensor((x - xm) / xs, dtype=torch.float32)


def entrenar(semilla, Xtr=Xtr, ytr=ytr, epocas=None, wd=None):
    epocas = epocas or HP["epocas"]; wd = HP["wd"] if wd is None else wd
    torch.manual_seed(semilla)
    net = nn.Sequential(nn.Linear(2, 64), nn.Tanh(), nn.Linear(64, 64), nn.Tanh(), nn.Linear(64, 2))
    opt = torch.optim.Adam(net.parameters(), 3e-3, weight_decay=wd)
    xt, yt = nx(Xtr), torch.tensor((ytr - ym) / ys, dtype=torch.float32)
    idx = torch.randint(len(xt), (len(xt),), generator=torch.Generator().manual_seed(semilla))  # bootstrap
    xt, yt = xt[idx], yt[idx]
    for ep in range(epocas):
        out = net(xt); mu, lv = out[:, 0], out[:, 1].clamp(-6, 3)
        loss = (0.5 * (lv + (yt - mu) ** 2 / lv.exp())).mean()
        opt.zero_grad(); loss.backward(); opt.step()
    return net


def predecir(nets, x):
    with torch.no_grad():
        o = torch.stack([n(nx(x)) for n in nets]).numpy()
    mu = o[..., 0] * ys + ym; var = np.exp(o[..., 1].clip(-6, 3)) * ys ** 2
    m = mu.mean(0)
    return m, np.sqrt(var.mean(0) + mu.var(0)), np.sqrt(mu.var(0))   # media, sd total, sd epistémica


# Hiperparámetros elegidos SOLO con datos de entrenamiento: se reserva el 20 % de las
# configuraciones de entrenamiento y se mide la NLL por semilla en ellas.
cfg_ids = np.unique(Xtr, axis=0)
rs = np.random.default_rng(0).permutation(len(cfg_ids))
reserva = {tuple(c) for c in cfg_ids[rs[: len(cfg_ids) // 5]]}
m_res = np.array([tuple(x) in reserva for x in Xtr])
grilla = [{"epocas": e, "wd": w} for e in (150, 400, 1000, 3000) for w in (1e-4, 1e-2)]
HP, mejor = None, np.inf
for hp in grilla:
    HP = hp
    ns = [entrenar(s, Xtr[~m_res], ytr[~m_res]) for s in range(3)]
    with torch.no_grad():
        o = torch.stack([n(nx(Xtr[m_res])) for n in ns]).numpy()
    mu = o[..., 0].mean(0) * ys + ym; var = np.exp(o[..., 1].clip(-6, 3)).mean(0) * ys ** 2 + (o[..., 0] * ys).var(0)
    nllv = float(np.mean(0.5 * np.log(var) + 0.5 * (ytr[m_res] - mu) ** 2 / var))
    print(hp, round(nllv, 4), flush=True)
    if nllv < mejor:
        mejor, hp_elegido = nllv, hp
HP = hp_elegido
print("elegido", HP, flush=True)
nets = [entrenar(s) for s in range(5)]
m_nn, sd_nn, sde_nn = predecir(nets, Xte)

# Referencia: polinomio de grado 2 por mínimos cuadrados, varianza residual constante
def poly(x):
    f, e = ((x - xm) / xs).T
    return np.stack([np.ones_like(f), f, e, f * f, e * e, f * e], 1)
beta, *_ = np.linalg.lstsq(poly(Xtr), ytr, rcond=None)
m_q = poly(Xte) @ beta; sd_q = np.full(28, np.std(ytr - poly(Xtr) @ beta, ddof=6))


def metricas(m, sd):
    err = m - mu_true
    r2 = 1 - np.sum(err ** 2) / np.sum((mu_true - mu_true.mean()) ** 2)
    z = stats.norm.ppf(0.95)
    cob = np.mean([np.mean(np.abs(l - mi) <= z * si) for l, mi, si in zip(Lte, m, sd)])
    rho = stats.spearmanr(m, mu_true).statistic
    mejor_pred = int(np.argmin(m))
    return {"MAE_media": float(np.mean(np.abs(err))), "RMSE_media": float(np.sqrt(np.mean(err ** 2))),
            "R2_medias": float(r2), "spearman": float(rho),
            "cobertura_90_por_semilla": float(cob),
            "sd_pred_media": float(np.mean(sd)), "sd_real_media": float(np.mean(sd_true)),
            "mejor_predicha": catalogo[mejor_pred], "L_real_de_mejor_predicha": float(mu_true[mejor_pred]),
            "brecha_vs_mejor_real": float(mu_true[mejor_pred] - mu_true.min())}


ee_true = sd_true / np.sqrt(100)
res = {"MLP": metricas(m_nn, sd_nn), "Cuadratica": metricas(m_q, sd_q),
       "ruido_ref": {"error_estandar_media_100_semillas": float(ee_true.mean()),
                     "rango_medias_reales": float(mu_true.max() - mu_true.min()),
                     "mejor_real": catalogo[int(np.argmin(mu_true))], "L_mejor_real": float(mu_true.min())},
       "n_train": int(len(ytr)), "hp_elegidos": HP, "n_configs_train": int(len(np.unique(Xtr, axis=0)))}
# Extrapolación: operación actual 16/40/50/25 (fuera del rango 8-14 de la 1ra)
base_L = np.array([r["L"] for r in ref["base"]])
mb, sb, _ = predecir(nets, np.array([[16.0, 50.0]]))
res["operacion_actual_extrapolada"] = {"pred": float(mb[0]), "sd_pred": float(sb[0]),
                                       "real": float(base_L.mean()), "sd_real": float(base_L.std(ddof=1))}
por_cfg = [{"accion": a, **catalogo[a], "L_real": float(mu_true[a]), "sd_real": float(sd_true[a]),
            "L_mlp": float(m_nn[a]), "sd_mlp": float(sd_nn[a]), "sd_epistemica_mlp": float(sde_nn[a]),
            "L_cuadratica": float(m_q[a])} for a in range(28)]
json.dump({"resumen": res, "por_config": por_cfg}, open(os.path.join(OUT, "mlp_resultados.json"), "w"), indent=1)
torch.save([n.state_dict() for n in nets], os.path.join(OUT, "mlp_ensamble.pt"))
print(json.dumps(res, indent=1))
