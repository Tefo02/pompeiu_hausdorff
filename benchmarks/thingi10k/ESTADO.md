# Estado da bateria Thingi10K

- Atualizado: 2026-11-28T23:35:37
- Fase atual: **1 - piloto**
- Pares com alguma execução: 200; pares com as 6 execuções (A+B, rep 1): 0
- Linhas no CSV: 600
- Último commit: 4dbace8 chore(bench): fix phase 2 sample (N=1000 per benchmark) and time estimate
- Espaço livre: 34.3 GB
- Retomar (a partir de `/home/matheus/dev/if/cg/pesquisa/pompeiu_hausdorff-thingi`):

```
cd /home/matheus/dev/if/cg/pesquisa/pompeiu_hausdorff-thingi
nohup setsid .venv/bin/python benchmarks/thingi10k/bench.py retomar >> benchmarks/thingi10k/log.txt 2>&1 &
```

Piloto: 50/200 pares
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
