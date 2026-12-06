# ¿Puede una red neuronal pronosticar el simulador CMI? (prueba del 06/12/2026)

Exploración posterior a la entrega (trabajo futuro). No toca la entrega. Código en `rham1978/SO`, rama `claude/project-thread-5n7bv7`, carpeta `rl/surrogate/`.

## Respuesta corta

Sí, ambas redes pronostican bien **el promedio** de L y su **dispersión**, sin simular, y son unas 10 000 veces más rápidas que el DES. Lo que ninguna red puede pronosticar es el ruido propio de cada semilla (unos ±22 pacientes por año). Tampoco separan configuraciones que difieren en menos de 3 a 5 pacientes, y en eso tampoco lo logra el DES con 100 semillas (error estándar 2,7). Sirven para tamizar configuraciones o para entrenar RL "en la imaginación". La decisión final igual se valida en el DES.

## Qué se hizo

- **Datos (DES rápido, 3 590 años simulados, ~55 min en 4 núcleos).** No se usó ninguna semilla de prueba (500 000+).
  - Entrenamiento del MLP: 105 configuraciones fijas enteras **fuera del catálogo** (1ra 8–14, eco 41–59), 10 semillas cada una (semillas 0–1 329).
  - Entrenamiento de la GRU: 1 500 años con políticas semana a semana (un tercio aleatoria uniforme, un tercio aleatoria "pegajosa" que cambia con probabilidad 0,15 por semana y un tercio fija al azar), semillas 2 000–3 499.
  - Prueba: las 28 acciones del catálogo (no vistas por el MLP) con las 100 semillas de validación de la entrega (10 000–10 099), más 100 años con política aleatoria uniforme y 100 con la pegajosa en las mismas semillas de validación.
- **MLP (configuración → L).** Ensamble de 5 redes 2×64 con salida gaussiana (media y varianza). Los hiperparámetros se eligieron con el 20 % de las configuraciones de entrenamiento. La referencia es una regresión cuadrática.
- **GRU (dinámica semanal).** Tres variantes:
  - *Secuencia*: estado inicial + acciones → 52 semanas de pacientes en el sistema y del estado, más una cabeza para la varianza anual de L. Es un ensamble de 3.
  - *Un paso, entrenada paso a paso*: (estado, acción) → estado siguiente y pacientes. Se encadena 52 veces realimentando su propia predicción.
  - *Un paso, entrenada encadenada*: la misma red, pero entrenada con retropropagación a través de las 52 semanas encadenadas.

## Resultados

**Tabla 1.** Error contra el DES en semillas de validación. L = pacientes promedio en el sistema. La mejor configuración fija real es 14/42/41/34, con L = 1 668,2.

| Modelo | Error por año, MAE (28 fijas) | Error de la media por configuración (MAE / R² / Spearman) | Mejor predicha (brecha real) | Cobertura IC 90 % | MAE / sesgo, política aleatoria | Tiempo por año |
|---|---|---|---|---|---|---|
| DES (referencia) | 0 | ± 2,7 (error estándar, 100 semillas) | 14/42/41/34 | — | — | 2,5 s |
| Oráculo: conoce la media verdadera | 21,8 | 0 | — | — | 23,0 / 0 | — |
| **MLP ensamble** | 22,2 | **3,4** / **0,81** / 0,90 | 8/48/41/34 (+0,35) | **90,5 %** | no aplica | < 1 ms |
| Cuadrática (referencia) | 22,1 | 3,9 / 0,78 / 0,91 | 14/42/41/34 (0) | 90,1 % | no aplica | < 1 ms |
| **GRU secuencia** | 22,3 | 4,4 / 0,72 / 0,87 | 10/46/41/34 (+2,3) | **86 %** (89 % en aleatoria) | 23,4 / −2,2 | 0,2 ms |
| GRU un paso, entrenada paso a paso | 81,2 | 83,5 / −63 / 0,42 | 10/46/59/16 (+6,2) | 85 % | **83,0 / +83,0** | 5 ms |
| GRU un paso, entrenada encadenada | 22,3 | 4,3 / 0,73 / 0,87 | 8/48/41/34 (+0,35) | 55 % (93 % en aleatoria) | 23,2 / +0,2 | 5 ms |

Cómo leer la tabla:

- El MAE por año casi no cambia entre modelos. Ese número lo domina el ruido de cada semilla, y ni el "oráculo", que conoce la media verdadera, baja de 21,8.
- La columna que importa es el error de la **media** por configuración. El R² máximo alcanzable ronda 0,93, porque la propia media del DES con 100 semillas tiene error ±2,7.
- Las 3 mejores configuraciones reales están a menos de 0,7 pacientes entre sí. Elegir 8/48/41/34 en vez de 14/42/41/34 es, en la práctica, un empate.

![Figura 1](resultados/fig1_medias_28_config.png)

**Figura 1.** L pronosticada vs L real en las 28 configuraciones del catálogo. Las barras horizontales muestran el IC 95 % de la media del DES. a) MLP (azul) y cuadrática (cruces). b) GRU de secuencia.

![Figura 2](resultados/fig2_error_por_semana.png)

**Figura 2.** Error por semana al encadenar 52 semanas. La línea gris es el piso de ruido, la diferencia natural entre semillas. La GRU de un paso entrenada paso a paso se descarrila desde la semana ~15. Entrenarla encadenada, o usar la de secuencia, elimina la acumulación de error: ambas quedan sobre el piso de ruido.

## Lecciones

1. **MLP:** pronostica bien la media (error 0,2 %) y la varianza (desviación estándar 28 pronosticada vs 27 real). Extrapola bien la operación actual 16/40/50/25, que queda fuera del rango de entrenamiento: pronostica 1 699 y el DES da 1 698. Con solo 2 variables, una cuadrática rinde igual. Es la misma idea que el kriging de SMAC‑SK, y la red solo ganaría con más palancas.
2. **GRU de secuencia:** es la más útil como *world model*. No acumula error, tiene la varianza anual calibrada y es la más rápida.
3. **Acumulación de error:** existe y es grande (+81 pacientes) si la red de un paso se entrena solo un paso adelante. Desaparece si se entrena encadenada. Para obtener la dispersión, muestrear ruido semanal independiente subestima la variabilidad (cobertura 55 %): el ruido real del DES está correlacionado entre semanas.
4. **Ranking:** se conserva en lo grueso (Spearman 0,87–0,90), y todas las redes, menos la de paso a paso, eligen una configuración del grupo de las mejores. No distinguen diferencias de 1 a 3 pacientes.
5. **Ahorro:** con 28 acciones y un DES de 2,5 s por año, el ahorro no cambia las conclusiones del proyecto. Rinde si se amplía el espacio de acciones o con el DES original, que tarda ~140 s por año.

## Archivos

- `codigo/`: `generar_datos.py`, `mlp_conf.py`, `gru_dinamica.py`, `figuras.py`
- `datos/`: años simulados (.npz)
- `modelos/`: pesos entrenados (.pt)
- `mlp_resultados.json`, `gru_resultados.json`: métricas completas

Para reproducir, desde `rl/`:

```
python surrogate/generar_datos.py DATOS val_fija val_unif val_peg mlp_train gru_train
python surrogate/mlp_conf.py DATOS ../referencias.json SALIDA
python surrogate/gru_dinamica.py DATOS ../referencias.json SALIDA
python surrogate/figuras.py SALIDA
```

`referencias.json` es el de la entrega: `3_datos_y_graficas/datos/principal/`.
