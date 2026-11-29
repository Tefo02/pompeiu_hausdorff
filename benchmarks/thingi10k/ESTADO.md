# Estado da bateria Thingi10K

- Atualizado: 2026-11-29T08:17:32
- Fase atual: **2 - amostra principal**
- Pares com alguma execução: 1750; pares com as 6 execuções (A+B, rep 1): 1750
- Linhas no CSV: 10500
- Último commit: 5176902 chore(bench): checkpoint fase 2 thingi10k (1700 pares)
- Espaço livre: 28.0 GB
- Retomar (a partir de `/home/matheus/dev/if/cg/pesquisa/pompeiu_hausdorff-thingi`):

```
cd /home/matheus/dev/if/cg/pesquisa/pompeiu_hausdorff-thingi
nohup setsid .venv/bin/python benchmarks/thingi10k/bench.py retomar >> benchmarks/thingi10k/log.txt 2>&1 &
```

Fase 2: 1750/2000 pares processados
<!--ESTIMATIVA-->
## Estimativa (a partir do piloto)

| N/benchmark | Fase 2 (h) | Fase 3 (h) | Total (h) |
|---:|---:|---:|---:|
| 500 | 10.1 | 2.5 | 12.5 |
| 600 | 12.1 | 2.5 | 14.6 |
| 700 | 14.1 | 2.5 | 16.6 |
| 800 | 16.1 | 2.5 | 18.6 |
| 900 | 18.1 | 2.5 | 20.6 |
| 1000 | 20.1 | 2.5 | 22.6 |

Pares do piloto: 200; fração com baseline >=1 s: 0.23; overhead por par assumido: 8.0s.
Maior N que cabe em 48 h: **1000**
<!--ESTIMATIVA-->
