# Relatório da bateria Thingi10K (TetWild e Decimação)

Comparação do motor best-first (baseline) com o IDA* (`idastar_fixed` e `idastar_bisection`).
ε = 1e-4, `max_factor` = 1e6, `normalize` = 1, tempo máximo de 180 s por execução. Detalhes do ambiente em `AMBIENTE.md`. Dados brutos em `resultados.csv`.

> **Revisão (2026-11-29).** Esta versão corrige a anterior (commit 6519b23) em seis pontos: (i) as razões de memória e tempo usam o mesmo conjunto de pares nos dois motores IDA* e descartam execuções curtas demais (< 20 ms) para o RSS ser medido; (ii) a razão de tempo é dada também pelo tempo da busca (`bound_time_ms`); (iii) a Fase 3 é descrita como os 150 pares mais lentos e inclui o limite inferior com timeouts; (iv) a Bateria B é comparada a um critério de memória real (RSS) e os OOMs do IDA* são identificados como falhas da etapa comum de pré-processamento; (v) a tabela de paridade cobre todas as repetições; (vi) a seção 3 nova resume as medições sem valor.

## 1. Amostra, exclusões e limitações de seleção

| Benchmark | Pool válido | Pares na amostra | Com as 6 execuções (A+B, rep. 1) | Piloto |
|:--|--:|--:|--:|--:|
| tetwild | 9975 | 1000 | 1000 | 100 |
| decim | 9994 | 1000 | 1000 | 100 |

Amostra estratificada por quartil de faces de A (semente 2026), com o dobro de peso no quartil superior (N = 1000 por benchmark). Os pares do piloto fazem parte da amostra.

**Exclusões:**

| Benchmark | Etapa | Motivo | Qtde |
|:--|:--|:--|--:|
| decim | validacao | faces não triangulares | 1 |
| tetwild | validacao | B tetwild: vértices inválidos | 17 |
| tetwild | validacao | faces não triangulares | 1 |

Candidatos excluídos foram substituídos pelo próximo sorteado do mesmo quartil, exceto falhas de decimação durante a execução (não há reposição).

## 2. Paridade em relação à baseline

Critério de `check_parity` (run_suite.py): *EXACT MATCH* = limites idênticos (<1e-8); *CONVERGED* = intervalos sobrepostos e gap ≤ ε·dA; *DIVERGENCE* = caso contrário (indicaria erro do IDA*).

| Bateria | Rep. | Motor | EXACT MATCH | CONVERGED | **DIVERGENCE** | Sem base (baseline falhou) | TIMEOUT/OOM/ERROR |
|:--|--:|:--|--:|--:|--:|--:|--:|
| A | 1 | idastar_fixed | 1725 | 266 | **0** | 0 | 9 |
| A | 1 | idastar_bisection | 1716 | 283 | **0** | 0 | 1 |
| A | 2 | idastar_fixed | 135 | 7 | **0** | 0 | 8 |
| A | 2 | idastar_bisection | 141 | 9 | **0** | 0 | 0 |
| A | 3 | idastar_fixed | 135 | 7 | **0** | 0 | 8 |
| A | 3 | idastar_bisection | 141 | 9 | **0** | 0 | 0 |
| B | 1 | idastar_fixed | 1332 | 233 | **0** | 393 | 42 |
| B | 1 | idastar_bisection | 1320 | 245 | **0** | 400 | 35 |

**Nenhuma divergência** em nenhuma bateria ou repetição.

## 3. Medições sem valor

A distância calculada é confiável em todas as execuções que terminaram (seção 2). Os problemas abaixo afetam as **medições** de memória, de tempo e o status de OOM.

| Problema | Execuções | Pares | O que não vale |
|:--|--:|--:|:--|
| Bateria A: execução com < 20 ms ou RSS ≤ 1 MB (no máx. 2 amostras de RSS) | 321 | 120 | pico de RSS (0.2–1.7 MB, valor logo após o `exec`) e tempo (piso de ~10 ms) |
| Bateria B: OOM, mas na Bateria A o RSS ficou < 200 MB | 240 (best_first 195, idastar_fixed 22, idastar_bisection 23) | 216 | o status OOM: caberiam em 200 MB de memória real |
| Bateria A: sem resultado (TIMEOUT) | 11 | 9 | não há medição (ausência, não falta de confiabilidade) |

Pares com pelo menos uma medição comprometida: **344** de 2000. As execuções curtas se concentram nas faixas pequenas:

| Faixa (subdiv. baseline) | Pares | Com RSS não medido |
|:--|--:|--:|
| <1e3 | 143 | 90 |
| 1e3–1e4 | 283 | 30 |
| 1e4–1e5 | 625 | 0 |
| >1e5 | 948 | 0 |

## 4. Razão de memória e tempo IDA*/baseline (Bateria A, repetição 1)

Conjunto comum: pares em que **os três motores** terminaram com status OK e todos tiveram RSS medido (seção 3). A faixa é o número de triângulos subdivididos **pela baseline**. Valores: mediana [Q1; Q3] da razão (menor = IDA* usa menos). O RSS é o do processo inteiro (malhas e BVH incluídos), o que dilui a economia da busca nos pares pequenos.

**Todos os pares**

| Faixa (subdiv. baseline) | n | fora do conjunto | fixed: RSS | bisection: RSS |
|:--|--:|--:|:--|:--|
| <1e3 | 53 | 90 | 0.999 [0.974; 1.001] | 0.998 [0.982; 1.000] |
| 1e3–1e4 | 253 | 30 | 0.935 [0.877; 0.982] | 0.931 [0.871; 0.973] |
| 1e4–1e5 | 625 | 0 | 0.794 [0.676; 0.879] | 0.795 [0.676; 0.878] |
| >1e5 | 940 | 8 | 0.237 [0.141; 0.399] | 0.237 [0.141; 0.399] |

**tetwild**

| Faixa (subdiv. baseline) | n | fora do conjunto | fixed: RSS | bisection: RSS |
|:--|--:|--:|:--|:--|
| <1e3 | 47 | 8 | 0.999 [0.989; 1.001] | 0.999 [0.984; 1.000] |
| 1e3–1e4 | 82 | 2 | 0.924 [0.878; 0.982] | 0.925 [0.848; 0.963] |
| 1e4–1e5 | 272 | 0 | 0.833 [0.721; 0.897] | 0.832 [0.720; 0.897] |
| >1e5 | 583 | 6 | 0.178 [0.110; 0.320] | 0.179 [0.109; 0.319] |

**decim**

| Faixa (subdiv. baseline) | n | fora do conjunto | fixed: RSS | bisection: RSS |
|:--|--:|--:|:--|:--|
| <1e3 | 6 | 82 | 0.980 [0.889; 1.001] | 0.974 [0.901; 1.000] |
| 1e3–1e4 | 171 | 28 | 0.938 [0.877; 0.982] | 0.932 [0.875; 0.974] |
| 1e4–1e5 | 353 | 0 | 0.772 [0.625; 0.858] | 0.771 [0.628; 0.861] |
| >1e5 | 357 | 2 | 0.327 [0.227; 0.462] | 0.328 [0.227; 0.462] |

Razão de **tempo**, mesmo conjunto. *Total* = tempo de parede do processo (inclui início do processo, leitura das malhas e BVH); *busca* = `bound_time_ms`, só a busca.

| Faixa | n | fixed: total | fixed: busca | bisection: total | bisection: busca |
|:--|--:|:--|:--|:--|:--|
| <1e3 | 53 | 0.998 [0.994; 1.002] | 0.989 [0.893; 1.040] | 0.998 [0.991; 1.001] | 0.950 [0.897; 0.994] |
| 1e3–1e4 | 253 | 1.202 [1.000; 1.500] | 1.256 [1.096; 1.777] | 1.002 [0.996; 1.202] | 1.053 [0.987; 1.271] |
| 1e4–1e5 | 625 | 1.340 [1.092; 1.861] | 1.395 [1.139; 2.047] | 1.103 [1.000; 1.360] | 1.124 [0.994; 1.451] |
| >1e5 | 940 | 2.784 [1.812; 3.521] | 2.901 [1.910; 3.615] | 1.813 [1.370; 2.158] | 1.870 [1.410; 2.206] |

O tempo total subestima o custo do IDA*, porque soma a todos os motores um custo fixo que não depende da busca. Use a coluna *busca* para o custo da proposta.

## 5. Razão de tempo nos pares da Fase 3 (3 repetições)

A Fase 3 repetiu os **150 pares mais lentos** da baseline (baseline ≥ 5.26 s na repetição 1). Não é amostra representativa dos pares em geral: vale para os casos difíceis.

- Pares com as 3 repetições OK na baseline e no fixed: **142**; na baseline e no bisection: **150**.
- Os 8 pares que faltam ao fixed são TIMEOUT **só do fixed** (o bisection completou todos). Excluí-los favorece o fixed; a linha "timeout = 180 s" dá o limite inferior com eles incluídos (o tempo real do fixed nesses pares é ≥ 180 s).

| Motor | Pares | Tempo médio por par (s) | Razão IDA*/baseline: média ± desvio (entre pares) | mediana |
|:--|--:|--:|:--|--:|
| best_first | 142 | 15.8 | 1 | 1 |
| idastar_fixed (só pares completos) | 142 | 38.4 | 2.58 ± 1.21 | 1.99 |
| idastar_fixed (timeout = 180 s) | 150 | 46.0 | ≥ 2.56 ± 1.18 | ≥ 2.01 |
| idastar_bisection (só os pares completos do fixed) | 142 | 25.8 | 1.73 ± 0.54 | 1.51 |
| idastar_bisection (todos) | 150 | 32.5 | 1.74 ± 0.54 | 1.60 |

Coeficiente de variação do tempo entre as 3 repetições (mediana [máximo] entre pares): best_first 0.3% [3.3%]; idastar_fixed 0.2% [2.0%]; idastar_bisection 0.2% [3.0%].

## 6. Bateria B (RLIMIT_AS = 200 MB)

| Motor | OK | OOM | TIMEOUT | ERROR |
|:--|--:|--:|--:|--:|
| best_first | 1565 | 435 | 0 | 0 |
| idastar_fixed | 1958 | 34 | 8 | 0 |
| idastar_bisection | 1965 | 34 | 1 | 0 |

`RLIMIT_AS` limita o **espaço de endereçamento** (memória virtual: tudo o que o processo reservou), não a memória física ocupada (RSS). Para separar as duas coisas, a tabela abaixo compara as falhas da Bateria B com o que a Bateria A mostra: quantas execuções de fato passaram de 200 MB de RSS (ou não terminaram).

| Motor | Falhas na Bateria B | Critério de memória real (Bateria A: RSS > 200 MB ou sem resultado) |
|:--|--:|--:|
| best_first | 435 | 240 |
| idastar_fixed | 42 | 20 |
| idastar_bisection | 35 | 12 |

Composição dos OOMs da Bateria B:

| Motor | OOM | Na Bateria A coube em 200 MB | Sem `bad_alloc` (`terminate`/sinal) | Mesmo par em que a baseline teve OOM, com RSS igual (±1 MB) | RSS na falha: mediana [Q1; Q3], máx. |
|:--|--:|--:|--:|--:|:--|
| best_first | 435 | 195 | 25 | — | 121 MB [70; 134], 182 MB |
| idastar_fixed | 34 | 22 | 23 | 34 | 128 MB [112; 148], 182 MB |
| idastar_bisection | 34 | 23 | 23 | 34 | 128 MB [112; 148], 182 MB |

- **Baseline:** 195 dos 435 OOMs (rodando sem limite, na Bateria A) ficaram abaixo de 200 MB de RSS. Nenhuma baseline com RSS acima de 159 MB na Bateria A passou na B: na prática, o limite agiu como um teto de cerca de 159 MB de RSS. A causa provável é a reserva de vetores 16× maiores que a malha (`src/BestFirstEngine.cpp:34,48`) e a duplicação por `conservativeResize`, que aumentam a memória virtual sem ocupar RAM.
- **IDA\*:** os OOMs do IDA* acontecem nos mesmos pares em que a baseline também teve OOM, com o mesmo RSS nos três motores. A falha ocorre numa etapa comum aos motores (leitura das malhas, BVH ou limites iniciais), **antes da busca**, e não é efeito do IDA*. A reserva de 16× só existe na baseline e não explica esses casos.
- Falhas sem `bad_alloc` (`terminate called without an active exception`) entram como OOM porque `run_timed_profile` classifica qualquer morte por sinal sob limite de memória como OOM (`benchmarks/run_suite.py:109-117`). É provável que o limite as tenha causado, mas isso não foi confirmado.
- Pares em que a baseline completou na Bateria B e o IDA* não: nenhum.

Conclusão: o IDA* falha muito menos que a baseline sob 200 MB, mas a contagem 435 × 34 OOMs superestima a diferença. Pelo critério de memória real, são 240 execuções da baseline contra 20 do fixed e 12 do bisection.

## 7. Reexpansões (passadas do IDA*): política fixa × bisseção

`ida_iterations` = número de passadas de limiar. Pares com status OK nos três motores (Bateria A, rep 1). Contagens não dependem da medição de tempo; as execuções curtas entram.

| Faixa (subdiv. baseline) | n | fixed: passadas | bisection: passadas | razão fixed/bisection | subdivididos fixed/bisection |
|:--|--:|:--|:--|:--|:--|
| <1e3 | 143 | 13 [5; 17] | 6 [3; 9] | 1.894 [1.625; 2.115] | 1.709 [1.359; 1.920] |
| 1e3–1e4 | 283 | 22 [20; 24] | 11 [9; 11] | 2.167 [2.083; 2.222] | 1.882 [1.780; 2.021] |
| 1e4–1e5 | 625 | 22 [20; 24] | 10 [9; 11] | 2.167 [2.091; 2.222] | 1.753 [1.592; 1.916] |
| >1e5 | 940 | 24 [21; 26] | 11 [10; 12] | 2.167 [2.089; 2.200] | 1.645 [1.491; 1.785] |

## 8. Timeouts (180 s), Bateria A, repetição 1

- **Todos os motores estouraram** (1 par): excluído de todas as comparações, como no artigo original.
  - decim_90151: faces A = 423924
- **Só o IDA\* estourou** (8 pares; só fixed: 8; só bisection: 0). Esses pares estão listados abaixo, mas **ficam fora** das razões das seções 4 e 7 (que exigem os três motores OK) e da linha "só pares completos" do fixed na seção 5. Neles o bisection terminou, perto do limite de 180 s, e com uma fração mínima da memória da baseline.

| Par | Faces A | Faces B | baseline: tempo | baseline: RSS | baseline: subdiv. | fixed | bisection |
|:--|--:|--:|--:|--:|--:|:--|:--|
| decim_471287 | 422132 | 211060 | 100.9 s | 462 MB | 1172233 | TIMEOUT | 140.5 s, 95 MB |
| decim_1088138 | 718788 | 359394 | 94.5 s | 831 MB | 2580505 | TIMEOUT | 128.4 s, 146 MB |
| tetwild_1088140 | 718788 | 79966 | 86.9 s | 5941 MB | 22790665 | TIMEOUT | 169.2 s, 117 MB |
| tetwild_1087143 | 718788 | 73328 | 85.2 s | 5769 MB | 22133122 | TIMEOUT | 165.0 s, 117 MB |
| tetwild_1088138 | 718788 | 75632 | 81.0 s | 5432 MB | 20809800 | TIMEOUT | 158.8 s, 117 MB |
| tetwild_1088051 | 718788 | 81630 | 72.7 s | 5092 MB | 18637392 | TIMEOUT | 149.5 s, 117 MB |
| tetwild_1514905 | 52424 | 16988 | 65.9 s | 4075 MB | 15353880 | TIMEOUT | 174.5 s, 29 MB |
| tetwild_1088281 | 731862 | 79788 | 59.5 s | 5140 MB | 15574405 | TIMEOUT | 122.8 s, 118 MB |

Mediana da baseline nesses pares: 83.1 s e 5116 MB.

Total de pares com Bateria A completa: 2000.

## 9. Outras limitações

- Execuções com status ERROR: **0**.
- Uma repetição por par nas Baterias A e B; só os 150 pares da Fase 3 (os mais lentos) têm 3 repetições.
- RSS: o amostrador lê `/proc/<pid>/status` a cada 10 ms e guarda o maior `VmHWM` (pico registrado pelo kernel). Nas execuções longas o pico é confiável (só se perde o crescimento nos últimos < 10 ms). Nas execuções com menos de 20 ms (ou RSS ≤ 1 MB) o valor é o do início do processo e foi descartado (seção 3). Medir com `os.wait4()` (`ru_maxrss`) eliminaria o problema.
- Tempo: há um piso de ~10 ms por execução (início do processo e leitura das malhas); tempos abaixo de ~20 ms não são resolvidos.
- A ordem dos motores é fixa (baseline sempre primeiro). Um efeito de cache (disco, CPU) a favor dos motores seguintes não foi avaliado; ele afetaria sobretudo os pares pequenos.
- `RLIMIT_AS` limita memória virtual, não RSS (seção 6). Um limite por cgroup (`MemoryMax`) mediria memória real.
- Os npz do Thingi10K são triangulados em quase todos os casos; malhas com faces de 4 vértices foram excluídas (seção 1). Malhas originalmente quad que o dataset já triangulou não são distinguíveis.
- Decimação feita com Blender 5.3 (Decimate, Collapse, razão 0,5), não necessariamente a mesma versão do artigo original.
- A amostra é um subconjunto (1000 por benchmark) dos ~9.9 mil pares dos originais; não reproduz o filtro de tempo do artigo exatamente.
- O caso opcional (4 pares de Kang et al.) não foi tentado neste relatório.
