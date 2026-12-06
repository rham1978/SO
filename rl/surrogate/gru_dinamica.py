"""
Redes recurrentes (GRU) que pronostican la dinámica semanal del DES.

Variables por semana k (0..51): estado observado o_k (11 conteos dinámicos de entorno.py),
palancas de la acción (1ra, eco; control y lab quedan determinados por el presupuesto)
y p_k = pacientes promedio en el sistema durante el período k (recompensa del entorno
reescalada: p_k = -1000 r_k / días_k).  L = Σ p_k días_k / 364.

  A "secuencia":  h0 = f(o_0); en cada semana entra solo la acción y la semana del año.
                  Pronostica p_k y o_{k+1} (media y varianza). No realimenta sus propias
                  predicciones del estado, así que no acumula error por realimentación.
  B "un paso":    entra (o_k, acción_k); pronostica p_k y o_{k+1} - o_k. Para pronosticar
                  un año se encadena: su propia predicción de o_{k+1} vuelve a entrar.
                  Muestreando el ruido predicho se obtiene una distribución de L.

Entrena con políticas sobre semillas de entrenamiento (gru_train) y se evalúa en
semillas de validación 10000+ (val_fija, val_unif, val_peg). Todas las políticas de
prueba son independientes del estado, así que comparar con la secuencia de acciones
que tomó el DES es exacto.
"""
import json, os, sys, time
import numpy as np
import torch, torch.nn as nn
from scipy import stats

torch.set_num_threads(4)
DATOS, REF, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
DIAS = np.array([4] + [7] * 50 + [10], np.float32)
ND = 11                                                   # dimensiones dinámicas del estado
H = 128


def cargar(nombre):
    d = np.load(os.path.join(DATOS, f"{nombre}.npz"))
    p = -1000.0 * d["r"] / DIAS
    return {"obs": d["obs"][:, :, :ND].astype(np.float32), "pal": d["pal"][:, :, [0, 2]].astype(np.float32),
            "p": p.astype(np.float32), "L": d["L"], "tipo": d["tipo"], "seed": d["seed"], "acc": None}


tr = cargar("gru_train")
om, osd = tr["obs"].reshape(-1, ND).mean(0), tr["obs"].reshape(-1, ND).std(0) + 1e-3
pm, psd = tr["p"].mean(), tr["p"].std()
am, asd = np.array([11.0, 50.0], np.float32), np.array([2.24, 5.48], np.float32)
sem = np.stack([np.sin(2 * np.pi * np.arange(52) / 52), np.cos(2 * np.pi * np.arange(52) / 52)], 1).astype(np.float32)


def tensores(D):
    o = (D["obs"] - om) / osd; a = (D["pal"] - am) / asd; p = (D["p"] - pm) / psd
    s = np.broadcast_to(sem, (len(o), 52, 2))
    return [torch.tensor(np.ascontiguousarray(x)) for x in (o, a, p, s)]


class Secuencia(nn.Module):
    def __init__(s):
        super().__init__()
        s.enc = nn.Sequential(nn.Linear(ND, H), nn.Tanh())
        s.gru = nn.GRU(4, H, batch_first=True)
        s.head = nn.Sequential(nn.Linear(H, H), nn.Tanh(), nn.Linear(H, 2 * (1 + ND)))
        s.head_varL = nn.Linear(H, 1)      # log-varianza de L anual (el ruido semanal está autocorrelacionado)

    def forward(s, o0, a, sm, con_varL=False):
        h, _ = s.gru(torch.cat([a, sm], -1), s.enc(o0).unsqueeze(0))
        mu, lv = s.head(h).chunk(2, -1)
        if con_varL:
            return mu, lv.clamp(-8, 4), s.head_varL(h[:, -1]).squeeze(-1).clamp(-8, 4)
        return mu, lv.clamp(-8, 4)


class UnPaso(nn.Module):
    def __init__(s):
        super().__init__()
        s.cell = nn.GRUCell(ND + 4, H)
        s.head = nn.Sequential(nn.Linear(H, H), nn.Tanh(), nn.Linear(H, 2 * (1 + ND)))

    def paso(s, o, a, sm, h):
        h = s.cell(torch.cat([o, a, sm], -1), h)
        mu, lv = s.head(h).chunk(2, -1)
        return mu, lv.clamp(-8, 4), h

    def forward(s, o, a, sm):              # forzado del profesor (estado real en cada paso)
        h = torch.zeros(len(o), H); M, V = [], []
        for k in range(52):
            mu, lv, h = s.paso(o[:, k], a[:, k], sm[:, k], h)
            M.append(mu); V.append(lv)
        return torch.stack(M, 1), torch.stack(V, 1)

    def forward_cerrado(s, o, a, sm):
        """Entrenamiento encadenado: el estado que entra es la propia predicción (no el real)."""
        h = torch.zeros(len(o), H); ok = o[:, 0]; M, V = [], []
        for k in range(52):
            mu, lv, h = s.paso(ok, a[:, k], sm[:, k], h)
            ok = ok + mu[:, 1:]
            M.append(torch.cat([mu[:, :1], ok], -1)); V.append(lv)
        return torch.stack(M, 1), torch.stack(V, 1)

    @torch.no_grad()
    def encadenar(s, o0, a, sm, muestrear=False, gen=None):
        h = torch.zeros(len(o0), H); o = o0; P, PV = [], []
        for k in range(52):
            mu, lv, h = s.paso(o, a[:, k], sm[:, k], h)
            y = mu + (torch.randn(mu.shape, generator=gen) * (0.5 * lv).exp() if muestrear else 0)
            P.append(y[:, 0]); PV.append(lv[:, 0].exp())
            o = o + y[:, 1:]
        return torch.stack(P, 1), torch.stack(PV, 1)


def objetivo(o, p, delta):
    nxt = o[:, 1:] - (o[:, :-1] if delta else 0)
    nxt = torch.cat([nxt, torch.zeros_like(o[:, :1])], 1)
    mask = torch.ones(o.shape[0], 52, 1 + ND); mask[:, -1, 1:] = 0
    return torch.cat([p.unsqueeze(-1), nxt], -1), mask


def nll(mu, lv, y, m):
    return ((0.5 * (lv + (y - mu) ** 2 / lv.exp())) * m).sum() / m.sum()


LSD = 30.0      # escala de L para la pérdida de la varianza anual


def entrenar(modelo, nombre, epocas=150, cerrado=False, semilla=0):
    path = os.path.join(OUT, f"gru_{nombre}.pt")
    if os.path.exists(path):                       # reutiliza un modelo ya entrenado con este código
        modelo.load_state_dict(torch.load(path)); return modelo
    torch.manual_seed(semilla)
    o, a, p, s = tensores(tr)
    n = len(o); idx = torch.randperm(n); iv, it = idx[: n // 10], idx[n // 10:]
    delta = isinstance(modelo, UnPaso) and not cerrado
    y, m = objetivo(o, p, delta)
    Lt = torch.tensor(tr["L"], dtype=torch.float32)
    dias = torch.tensor(DIAS)
    opt = torch.optim.Adam(modelo.parameters(), 2e-3)
    sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epocas)
    if isinstance(modelo, Secuencia):
        def fwd(ii):
            return modelo(o[ii, 0], a[ii], s[ii])
    elif cerrado:
        def fwd(ii):
            return modelo.forward_cerrado(o[ii], a[ii], s[ii])
    else:
        def fwd(ii):
            return modelo(o[ii], a[ii], s[ii])

    def perdida(ii):
        if isinstance(modelo, Secuencia):
            mu, lv, lvL = modelo(o[ii, 0], a[ii], s[ii], con_varL=True)
            Lp = ((mu[..., 0].detach() * psd + pm) * dias).sum(-1) / 364.0
            nllL = (0.5 * (lvL + ((Lt[ii] - Lp) / LSD) ** 2 / lvL.exp())).mean()
            return nll(mu, lv, y[ii], m[ii]) + nllL
        mu, lv = fwd(ii)
        return nll(mu, lv, y[ii], m[ii])
    mejor, estado, t0 = 1e9, None, time.time()
    for ep in range(epocas):
        modelo.train()
        for b in it[torch.randperm(len(it))].split(64):
            loss = perdida(b)
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(modelo.parameters(), 1.0); opt.step()
        sch.step()
        with torch.no_grad():
            modelo.eval(); lval = perdida(iv).item()
        if lval < mejor:
            mejor, estado = lval, {k: v.clone() for k, v in modelo.state_dict().items()}
        if ep % 25 == 0:
            print(nombre, ep, f"nll val {lval:.3f}", f"{time.time()-t0:.0f}s", flush=True)
    modelo.load_state_dict(estado)
    torch.save(estado, os.path.join(OUT, f"gru_{nombre}.pt"))
    return modelo


def L_de(pk):            # pk en pacientes (escala real), (n, 52)
    return (pk * DIAS).sum(-1) / 364.0


def predecir(modelo, D, n_muestras=40):
    o, a, p, s = tensores(D)
    with torch.no_grad():
        if isinstance(modelo, list):                                   # ensamble de Secuencia
            pks, vs = [], []
            for mo in modelo:
                mo.eval(); mu, lv, lvL = mo(o[:, 0], a, s, con_varL=True)
                pks.append(mu[..., 0].numpy() * psd + pm); vs.append(np.exp(lvL.numpy()) * LSD ** 2)
            pk = np.mean(pks, 0); Ls = np.stack([L_de(x) for x in pks])
            sdL = np.sqrt(np.mean(vs, 0) + Ls.var(0))                  # aleatoria + epistémica
            return pk, Ls.mean(0), sdL
        modelo.eval()
        pk_det, _ = modelo.encadenar(o[:, 0], a, s)
        pk = pk_det.numpy() * psd + pm
        g = torch.Generator().manual_seed(1)
        Ls = np.stack([L_de(modelo.encadenar(o[:, 0], a, s, True, g)[0].numpy() * psd + pm) for _ in range(n_muestras)])
        # Media: encadenado determinista (con la media predicha). Dispersión: encadenados con
        # ruido muestreado. (La media de los muestreados queda sesgada: el ruido semanal
        # independiente se propaga por la dinámica no lineal.)
        return pk, L_de(pk), Ls.std(0)


if __name__ == "__main__":
    A = [entrenar(Secuencia(), f"secuencia_{i}", semilla=i) for i in range(3)]
    B = entrenar(UnPaso(), "un_paso")
    C = entrenar(UnPaso(), "un_paso_encadenado", cerrado=True)
    ref = json.load(open(REF))
    mu_true = np.array([np.mean([r["L"] for r in ref["tamizaje"][str(a)]]) for a in range(28)])
    z = stats.norm.ppf(0.95)
    res, curvas = {}, {}
    for conj in ("val_fija", "val_unif", "val_peg"):
        D = cargar(conj); Lt = D["L"]
        for nombre, mod in (("secuencia", A), ("un_paso", B), ("un_paso_encadenado", C)):
            t0 = time.time(); pk, Lp, sd = predecir(mod, D); dt = time.time() - t0
            e = Lp - Lt
            r = {"n": int(len(Lt)), "MAE_L": float(np.abs(e).mean()), "sesgo_L": float(e.mean()),
                 "R2_por_semilla": float(1 - np.sum(e ** 2) / np.sum((Lt - Lt.mean()) ** 2)),
                 "corr_por_semilla": float(np.corrcoef(Lp, Lt)[0, 1]),
                 "cobertura_90": float(np.mean(np.abs(e) <= z * sd)), "sd_pred_media": float(sd.mean()),
                 "seg_por_anio_red": dt / len(Lt)}
            rmse_sem = np.sqrt(((pk - D["p"]) ** 2).mean(0))
            curvas[f"{conj}/{nombre}"] = rmse_sem.tolist()
            if conj == "val_fija":
                acc = np.array([int(t) for t in np.repeat(np.arange(28), 20)])
                mp = np.array([Lp[acc == a_].mean() for a_ in range(28)])
                r["R2_medias_28"] = float(1 - np.sum((mp - mu_true) ** 2) / np.sum((mu_true - mu_true.mean()) ** 2))
                r["MAE_medias_28"] = float(np.abs(mp - mu_true).mean())
                r["spearman_28"] = float(stats.spearmanr(mp, mu_true).statistic)
                b = int(np.argmin(mp)); r["mejor_predicha"] = ref["catalogo"][b]
                r["brecha_vs_mejor_real"] = float(mu_true[b] - mu_true.min())
                r["L_medias_pred"] = mp.tolist()
            res[f"{conj}/{nombre}"] = r
            print(conj, nombre, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k != "L_medias_pred"}, flush=True)
        # Piso de ruido: pronosticar cada año con la media verdadera de su política
        if conj == "val_fija":
            acc = np.repeat(np.arange(28), 20); e0 = mu_true[acc] - Lt
            res["val_fija/oraculo_media"] = {"MAE_L": float(np.abs(e0).mean()),
                                             "R2_por_semilla": float(1 - np.sum(e0 ** 2) / np.sum((Lt - Lt.mean()) ** 2))}
            sd_k = np.sqrt(np.mean([D["p"][acc == a_].var(0, ddof=1) for a_ in range(28)], 0))
            curvas["val_fija/sd_entre_semillas"] = sd_k.tolist()
        else:
            e0 = Lt.mean() - Lt
            res[f"{conj}/oraculo_media"] = {"MAE_L": float(np.abs(e0).mean()), "R2_por_semilla": 0.0}
            curvas[f"{conj}/sd_entre_semillas"] = D["p"].std(0, ddof=1).tolist()
    json.dump({"resumen": res, "rmse_por_semana": curvas, "mu_true_28": mu_true.tolist()},
              open(os.path.join(OUT, "gru_resultados.json"), "w"), indent=1)
