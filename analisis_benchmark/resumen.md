# Resumen benchmark HCMS

```
metodo  n_seeds  reps_medias  J_media  J_ic95_lo  J_ic95_hi  J_mejor  J_peor  ATS_pen    C  circuito  sin_atencion  tiempo_min  ranking
    M4       15       300.00   234.81     233.77     235.85   232.34  240.19   211.93 1.30   1866.68         46.27       86.17        1
  M4RF       15       300.00   252.96     249.44     256.47   240.78  262.07   229.16 1.31   1675.88         59.80       67.98        2
    M7       15       300.00   255.33     251.16     259.50   243.17  269.54   226.18 1.38   1696.13         76.07      125.20        3
    M8       15       309.53   258.00     252.89     263.12   245.26  275.04   225.45 1.42   1685.62         95.90       63.82        4
    RS       15       300.00   258.30     256.04     260.56   248.26  265.56   232.93 1.33   1652.97         81.24       54.64        5
    SA       15       300.00   260.39     256.00     264.78   249.11  280.94   238.57 1.28   1580.19         56.33       46.55        6
   M10       15       300.00   263.65     260.21     267.10   251.61  273.53   236.32 1.35   1591.07         71.22       73.59        7
   M11       15       323.93   264.81     258.71     270.90   250.60  283.35   233.10 1.41   1614.78         78.65       97.38        8
   M13       15       290.00   269.78     266.23     273.34   261.00  282.85   240.78 1.38   1463.83         78.71       80.79        9
```

```
Bloques completos (seeds con todos los metodos): 15; metodos: ['M10', 'M11', 'M13', 'M4', 'M4RF', 'M7', 'M8', 'RS', 'SA']
Friedman chi2=65.063  p=4.69e-11
Rango medio (1=mejor J): M4=1.00, M4RF=3.60, M7=4.30, M8=4.67, RS=4.93, SA=5.73, M11=6.07, M10=6.57, M13=8.13
Pares significativos (Holm, alfa=0.05): M10 vs M4 (dif +28.8), M10 vs M4RF (dif +10.7), M10 vs M8 (dif +5.7), M11 vs M4 (dif +30.0), M13 vs M4 (dif +35.0), M13 vs M4RF (dif +16.8), M13 vs M7 (dif +14.5), M13 vs M8 (dif +11.8), M13 vs RS (dif +11.5), M4 vs M4RF (dif -18.1), M4 vs M7 (dif -20.5), M4 vs M8 (dif -23.2), M4 vs RS (dif -23.5), M4 vs SA (dif -25.6)
Nota: p alto = falta de evidencia de diferencia, no equivalencia.
```
