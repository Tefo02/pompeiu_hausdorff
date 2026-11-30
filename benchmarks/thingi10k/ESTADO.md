# Estado da bateria Thingi10K

- Atualizado: 2026-11-30T01:50 (recuperação); bateria principal: 2026-11-29T18:59:04
- Fase atual: **concluída (Fases 1-3) e recuperação concluída (R1, calib, R2, R3); relatório regenerado**
- Pares com alguma execução: 2000; pares com as 6 execuções (A+B, rep 1): 2000
- Linhas no CSV: 12900
- Último commit: ver `git log` (branch bench/thingi10k)
- Espaço livre: 25.2 GB
- Retomar a bateria principal (não é necessário; a partir de `/home/matheus/dev/if/cg/pesquisa/pompeiu_hausdorff-thingi`):

```
cd /home/matheus/dev/if/cg/pesquisa/pompeiu_hausdorff-thingi
nohup setsid .venv/bin/python benchmarks/thingi10k/bench.py retomar >> benchmarks/thingi10k/log.txt 2>&1 &
```


## Recuperação (`recuperar.py`, resultados em `recuperacao.csv`, log em `recuperacao_log.txt`)

`resultados.csv` não foi alterado. RSS das reexecuções: pico exato via `wait4()` (`medir_rss.c`, binário em `build/medir_rss`).

| Etapa | O que refez | Execuções | Resultado | Concluída |
|:--|:--|--:|:--|:--|
| R1 | Bateria A, 3 motores, pares com execução < 20 ms ou RSS ≤ 1 MB | 360 (120 pares) | 360/360 reproduzem os limites originais; RSS 3.8–5.1 MB | 2026-11-29T20:27 |
| calib | Bateria A, 30 pares médios (semente 2026) | 90 | razão novo/antigo: RSS 0.996, tempo 0.995 | 2026-11-29T20:29 |
| R2 | Bateria C (cgroup MemoryMax=200M, sem swap), 3 motores, pares com OOM na B | 1305 (435 pares) | OOM: baseline 235, fixed 10, bisection 10 (B: 435 × 34 × 34) | 2026-11-30T01:04 |
| R3 | idastar_fixed com limite de 900 s, pares em que só ele estourou 180 s | 8 | 8/8 OK, 193–327 s, EXACT MATCH | 2026-11-30T01:40 |

Nenhuma divergência. Único par ainda sem medição completa: decim_90151 (todos os motores estouram 180 s; excluído).

Para refazer uma etapa (retomável; pula o que já está em `recuperacao.csv`):

```
cd /home/matheus/dev/if/cg/pesquisa/pompeiu_hausdorff-thingi/benchmarks/thingi10k
nohup setsid ../../.venv/bin/python recuperar.py ETAPA >> recuperacao_log.txt 2>&1 &   # ETAPA = R1|calib|R2|R3|todas
../../.venv/bin/python relatorio.py   # regenera RELATORIO.md
```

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
