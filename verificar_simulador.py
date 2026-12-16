#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Comprueba que simulador_clinica_baseline.py coincide con la versión congelada.
Uso: python verificar_simulador.py   (sale con código 1 si no coincide)
En los runners: from verificar_simulador import verificar; verificar()
Para saltar la comprobación a propósito: ALLOW_SIM_MISMATCH=1
"""
import hashlib, json, os, sys

_DIR = os.path.dirname(os.path.abspath(__file__))


def verificar(archivo=None):
    man = json.load(open(os.path.join(_DIR, "SIMULADOR_CONGELADO.json")))
    esperado = man["version_congelada"]["sha256"]
    # HCMS: los modulos importan simulador_corregido/ antes que el de la raiz; se verifica ESE archivo.
    corregido = os.path.join(_DIR, "simulador_corregido", "simulador_clinica_baseline.py")
    ruta = archivo or (corregido if os.path.exists(corregido) else os.path.join(_DIR, man["version_congelada"]["archivo"]))
    real = hashlib.sha256(open(ruta, "rb").read()).hexdigest()
    ok = real == esperado
    msg = f"simulador {'OK' if ok else 'DISTINTO'}: {real[:12]} (esperado {esperado[:12]}, commit {man['version_congelada']['commit']})"
    if not ok and not os.environ.get("ALLOW_SIM_MISMATCH"):
        raise SystemExit("ERROR: " + msg + ". Defina ALLOW_SIM_MISMATCH=1 para continuar a propósito.")
    print(msg, flush=True)
    return ok


if __name__ == "__main__":
    sys.exit(0 if verificar() else 1)
