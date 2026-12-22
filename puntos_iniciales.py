#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Puntos de partida distintos por macro-seed para los métodos locales
(ASTRO-DF M11 y SPSA M13).

Motivo: con x0 = centro del espacio, las 15 macro-seeds de ASTRO-DF devolvieron
la misma configuración (una sola trayectoria). Aquí cada macro-seed parte de un
punto de una secuencia de Sobol con scrambling fijo, en [0,1]^12 (espacio
normalizado de los módulos). La lista es la misma para todos los métodos locales.

Uso:
    python puntos_iniciales.py            # imprime la tabla de x0 por seed
"""
import numpy as np
from scipy.stats import qmc

SOBOL_SEED = 2026
N_DIM = 12
N_PUNTOS = 16          # potencia de 2 (Sobol balanceado); alcanza para seeds 0..15


def x0_norm(macro_seed: int) -> np.ndarray:
    """Punto inicial normalizado [0,1]^12 para la macro-seed dada."""
    if not (0 <= macro_seed < N_PUNTOS):
        raise ValueError(f"macro_seed debe estar en [0, {N_PUNTOS - 1}]")
    pts = qmc.Sobol(d=N_DIM, scramble=True, seed=SOBOL_SEED).random(N_PUNTOS)
    return pts[macro_seed]


def x0_dict(macro_seed: int, modulo) -> dict:
    """Punto inicial como dict de parámetros reales, usando el _norm_to_cfg del módulo."""
    return modulo._norm_to_cfg(x0_norm(macro_seed))


if __name__ == "__main__":
    import modulo_11_astrodf as m11
    print("seed | " + " ".join(n[:10].ljust(10) for n in m11._ASTRO_PARAM_NAMES))
    for s in range(15):
        d = x0_dict(s, m11)
        print(f"{s:>4} | " + " ".join(
            (f"{d[n]:.2f}" if isinstance(d[n], float) else str(d[n])).ljust(10)
            for n in m11._ASTRO_PARAM_NAMES))
