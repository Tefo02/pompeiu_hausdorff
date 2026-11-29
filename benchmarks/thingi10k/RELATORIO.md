# Relatório da bateria Thingi10K (TetWild e Decimação)

Comparação do motor best-first (baseline) com o IDA* (`idastar_fixed` e `idastar_bisection`).
ε = 1e-4, `max_factor` = 1e6, `normalize` = 1, tempo máximo de 180 s por execução. Detalhes do ambiente em `AMBIENTE.md`. Dados brutos em `resultados.csv`.

## 1. Amostra, exclusões e limitações de seleção

| Benchmark | Pool válido | Pares na amostra | Com as 6 execuções (A+B) | Piloto |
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

| Bateria | Motor | EXACT MATCH | CONVERGED | **DIVERGENCE** | Sem base (baseline falhou) | TIMEOUT/OOM/ERROR |
|:--|:--|--:|--:|--:|--:|--:|
| A | idastar_fixed | 1725 | 266 | **0** | 0 | 9 |
| A | idastar_bisection | 1716 | 283 | **0** | 0 | 1 |
| B | idastar_fixed | 1332 | 233 | **0** | 393 | 42 |
| B | idastar_bisection | 1320 | 245 | **0** | 400 | 35 |

**Nenhuma divergência** em nenhuma bateria ou repetição.

## 3. Razão de memória IDA*/baseline (Bateria A, repetição 1)

Pares em que a baseline e o motor IDA* terminaram com status OK. A faixa é o número de triângulos subdivididos **pela baseline**. Valores: mediana [Q1; Q3] da razão do pico de RSS (menor = IDA* usa menos memória).

**Todos os pares**

| Faixa (subdiv. baseline) | n | fixed: RSS | bisection: RSS |
|:--|--:|:--|:--|
| <1e3 | 143 | 0.974 [0.741; 1.000] | 0.897 [0.645; 1.000] |
| 1e3–1e4 | 283 | 0.940 [0.879; 0.996] | 0.933 [0.867; 0.978] |
| 1e4–1e5 | 625 | 0.794 [0.676; 0.879] | 0.795 [0.676; 0.878] |
| >1e5 | 940 | 0.237 [0.141; 0.399] | 0.235 [0.141; 0.396] |

**tetwild**

| Faixa (subdiv. baseline) | n | fixed: RSS | bisection: RSS |
|:--|--:|:--|:--|
| <1e3 | 55 | 0.999 [0.971; 1.001] | 0.998 [0.957; 1.000] |
| 1e3–1e4 | 84 | 0.926 [0.878; 0.988] | 0.927 [0.851; 0.970] |
| 1e4–1e5 | 272 | 0.833 [0.721; 0.897] | 0.832 [0.720; 0.897] |
| >1e5 | 583 | 0.178 [0.110; 0.320] | 0.177 [0.107; 0.316] |

**decim**

| Faixa (subdiv. baseline) | n | fixed: RSS | bisection: RSS |
|:--|--:|:--|:--|
| <1e3 | 88 | 0.893 [0.696; 1.000] | 0.703 [0.603; 0.935] |
| 1e3–1e4 | 199 | 0.944 [0.880; 0.998] | 0.938 [0.872; 0.982] |
| 1e4–1e5 | 353 | 0.772 [0.625; 0.858] | 0.771 [0.628; 0.861] |
| >1e5 | 357 | 0.327 [0.227; 0.462] | 0.327 [0.226; 0.461] |

Razão de **tempo** IDA*/baseline na repetição 1 da Bateria A, pelas mesmas faixas:

| Faixa | n | fixed: tempo | bisection: tempo |
|:--|--:|:--|:--|
| <1e3 | 143 | 0.990 [0.990; 1.000] | 0.990 [0.981; 0.995] |
| 1e3–1e4 | 283 | 1.252 [1.000; 1.666] | 1.002 [0.995; 1.242] |
| 1e4–1e5 | 625 | 1.340 [1.092; 1.861] | 1.103 [1.000; 1.360] |
| >1e5 | 940 | 2.784 [1.812; 3.521] | 1.817 [1.370; 2.158] |

## 4. Razão de tempo nos pares da Fase 3 (3 repetições)

Pares com 3 repetições completas e status OK nos 3 motores: **142** de 150 escolhidos. Os demais tiveram TIMEOUT em algum motor (180 s) e ficam **fora** desta média; como quem estoura é quase sempre o IDA*, a razão de tempo aqui é **subestimada** (viés a favor do IDA*). Ver seção 7.

| Motor | Tempo médio por par (s) | Razão IDA*/baseline: média ± desvio (entre pares) | mediana |
|:--|--:|:--|--:|
| best_first | 15.8 | 1 | 1 |
| idastar_fixed | 38.4 | 2.58 ± 1.21 | 1.99 |
| idastar_bisection | 25.8 | 1.73 ± 0.54 | 1.51 |

Coeficiente de variação do tempo entre as 3 repetições (mediana entre pares): best_first 0.2%; idastar_fixed 0.2%; idastar_bisection 0.2%.

## 5. Bateria B (RLIMIT_AS = 200 MB)

| Motor | OK | OOM | TIMEOUT | ERROR |
|:--|--:|--:|--:|--:|
| best_first | 1565 | 435 | 0 | 0 |
| idastar_fixed | 1958 | 34 | 8 | 0 |
| idastar_bisection | 1965 | 34 | 1 | 0 |

- **best_first**: 435 OOM; RSS no momento da falha: mediana 121 MB [70; 134], máximo 182 MB; 354 abaixo de 140 MB (70% do limite).
- **idastar_fixed**: 34 OOM; RSS no momento da falha: mediana 128 MB [112; 148], máximo 182 MB; 22 abaixo de 140 MB (70% do limite).
- **idastar_bisection**: 34 OOM; RSS no momento da falha: mediana 128 MB [112; 148], máximo 182 MB; 22 abaixo de 140 MB (70% do limite).

RSS bem abaixo de 200 MB no momento do OOM indica que o **espaço de endereçamento** (`RLIMIT_AS`) se esgotou pela pré-alocação de 16× e pela duplicação dos vetores, e não por memória realmente ocupada. O limite mede memória virtual, não RSS.

Pares em que a baseline completou na Bateria B e o IDA* não: nenhum.

## 6. Reexpansões (passadas do IDA*): política fixa × bisseção

`ida_iterations` = número de passadas de limiar. Pares com status OK nos dois motores (Bateria A, rep 1).

| Faixa (subdiv. baseline) | n | fixed: passadas | bisection: passadas | razão fixed/bisection | subdivididos fixed/bisection |
|:--|--:|:--|:--|:--|:--|
| <1e3 | 143 | 13 [5; 17] | 6 [3; 9] | 1.894 [1.625; 2.115] | 1.709 [1.359; 1.920] |
| 1e3–1e4 | 283 | 22 [20; 24] | 11 [9; 11] | 2.167 [2.083; 2.222] | 1.882 [1.780; 2.021] |
| 1e4–1e5 | 625 | 22 [20; 24] | 10 [9; 11] | 2.167 [2.091; 2.222] | 1.753 [1.592; 1.916] |
| >1e5 | 940 | 24 [21; 26] | 11 [10; 12] | 2.167 [2.089; 2.200] | 1.645 [1.491; 1.785] |

## 7. Timeouts (180 s), Bateria A, repetição 1

- **Todos os motores estouraram** (1 pares): excluídos da comparação, como no artigo original.
  - decim_90151: faces A = 423924
- **Só o IDA* estourou** (8 pares; só fixed: 8; só bisection: 0). Esses pares **não foram descartados**: mostram o custo de tempo da proposta.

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

## 8. Outras limitações

- Execuções com status ERROR: **0**.
- Uma repetição por par nas Baterias A e B; só os pares da Fase 3 têm 3 repetições (e foram escolhidos entre os mais lentos, o que não é amostra representativa para a razão de tempo geral).
- A Fase 3 usa apenas pares em que a baseline levou ≥ 1 s; a razão de tempo dela **não** vale para os pares pequenos.
- Os npz do Thingi10K já são triangulados; quads só são detectáveis quando o npz expõe faces de 4 vértices (foram excluídos). Malhas originalmente quad que o dataset triangulou não são distinguíveis.
- Decimação feita com Blender 5.3 (Decimate, Collapse, razão 0,5), não necessariamente a mesma versão do artigo original.
- A amostra é um subconjunto (1000 por benchmark) dos ~9.9 mil pares dos originais; não reproduz o filtro de tempo do artigo exatamente.
- Pico de RSS amostrado a cada 10 ms (`/proc/<pid>/status`): picos mais curtos podem ser subestimados.
- `RLIMIT_AS` limita memória virtual; ver seção 5.
- O caso opcional (4 pares de Kang et al.) não foi tentado neste relatório.
