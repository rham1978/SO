"""Objetivo = tiempo total en el sistema (TTS, como IFORS), SIN tocar el simulador congelado.
Se activa solo si HCMS_OBJETIVO=tts y esta carpeta esta en PYTHONPATH (los procesos hijos la heredan).
Al importarse 'simulador_clinica_baseline', run_once devuelve J_hcms = tts_full_days_mean (el resto de KPI no cambia)."""
import os, sys, importlib.abc, importlib.machinery

if os.environ.get("HCMS_OBJETIVO") == "tts":
    _NOMBRE = "simulador_clinica_baseline"

    class _Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path, target=None):
            if name != _NOMBRE:
                return None
            sys.meta_path.remove(self)                       # evita recursion
            try:
                spec = importlib.machinery.PathFinder.find_spec(name, path)
            finally:
                sys.meta_path.insert(0, self)
            if spec is None or spec.loader is None:
                return None
            orig = spec.loader.exec_module

            def exec_module(module, _orig=orig):
                _orig(module)
                run0 = module.run_once

                def run_once(*a, **k):
                    r = run0(*a, **k)
                    r["J_hcms_original"] = r.get("J_hcms")
                    r["J_hcms"] = r["tts_full_days_mean"]
                    return r
                module.run_once = run_once
            spec.loader.exec_module = exec_module
            return spec

    sys.meta_path.insert(0, _Finder())
