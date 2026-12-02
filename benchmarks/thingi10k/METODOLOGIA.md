# Metodologia da bateria Thingi10K (TetWild e Decimação)

Este documento descreve como a bateria foi montada e executada: dados, amostragem, fases, baterias de memória, medições, recuperação das medições inválidas e análise. Os resultados estão em `RELATORIO.md`; o ambiente (hardware, sistema e versões), em `AMBIENTE.md`; a situação atual e os comandos de retomada, em `ESTADO.md`.

Tudo o que está aqui foi tirado do código (`bench.py`, `recuperar.py`, `relatorio.py`, `../run_suite.py`, `../profile_runner.py`, `../generate_test_suite.py`, `main.cpp`) e dos manifestos gravados durante a execução.

## 1. Objetivo

Comparar, no mesmo binário (`build/pompeiu_hausdorff`), o motor de busca original **best-first** (baseline) com duas variantes do **IDA\*** (busca em profundidade com aprofundamento iterativo por limiar) no cálculo da distância de Pompeiu-Hausdorff entre pares de malhas do Thingi10K, medindo:

- se o resultado é o mesmo (paridade dos limites inferior e superior);
- a memória (pico de RSS) e o tempo;
- quantas execuções falham sob um limite de 200 MB de memória.

## 2. Programa e parâmetros

Chamada, igual em todas as execuções:

```
build/pompeiu_hausdorff A.obj B.obj 1e-4 1000000 1 <motor>
```

| Parâmetro | Valor | Significado |
|:--|:--|:--|
| `tol` (ε) | `1e-4` | Para quando `upper_max − lower ≤ ε` |
| `max_factor` | `1000000` | Teto de faces/vértices da subdivisão de A, como múltiplo do tamanho de A |
| `normalize` | `1` | ε é relativo à diagonal da caixa envolvente de A (`dA`) |
| Tempo máximo | 180 s | Por execução (900 s só na etapa R3, seção 8) |

Motores (`main.cpp`):

| Nome na linha de comando | Motor | Política de limiar entre passadas |
|:--|:--|:--|
| `best_first` | Best-first original | — |
| `idastar_fixed` | IDA\* | `FixedDecay`: novo limiar = `upper_max − max(ε·dA, 0,25·(upper_max − lower))` |
| `idastar_bisection` | IDA\* | `Bisection`: novo limiar = ponto médio entre `lower` e `upper_max` |

Nas duas políticas o limiar é mantido entre `lower + ε·dA` e um valor logo abaixo de `upper_max` (`src/IDAStarEngine.cpp`, função que escolhe o próximo limiar).

O binário retorna **1 em caso de sucesso** (convenção do código original) e imprime `dA`, `lower`, `upper_max`, `bvh_time(ms)`, `bound_time(ms)`, `subdivided_faces` e, no IDA\*, `ida_iterations`. Esses valores são lidos da saída padrão por `parse_binary_stdout` (`benchmarks/profile_runner.py`).

## 3. Dados

### 3.1 Origem

Thingi10K, revisão fixa **v1.5.0** do repositório no Hugging Face (`Thingi10K/Thingi10K`), na variante npz (malhas já trianguladas):

| Arquivo | Conteúdo | Uso |
|:--|:--|:--|
| `Thingi10K_npz.tar.gz` (4,1 GB) | Malhas originais | Malha A dos dois benchmarks |
| `Thingi10K_tetwild_npz.tar.gz` (2,0 GB) | Superfícies geradas pelo TetWild (`tetwild/10k_surface_npz/<id>.npz`) | Malha B do benchmark tetwild |
| `metadata/geometry_data.csv` | Número de faces de cada modelo original | Pool e estratos |
| `metadata/tetwild_geometry_data.csv` | Idem, para a versão TetWild | Pool do tetwild |

As URLs estão em `manifesto.json` (`origem`). Os quatro IDs marcados como corrompidos pelo pacote `thingi10k` (49911, 74463, 286163, 77942) são descartados.

### 3.2 Os dois benchmarks

| Benchmark | Malha A | Malha B |
|:--|:--|:--|
| `tetwild` | Modelo original | Superfície TetWild do mesmo modelo |
| `decim` | Modelo original | A decimada a 50% das faces no Blender (modificador Decimate, modo Collapse, malha exportada triangulada), por `decimate_with_blender` de `benchmarks/generate_test_suite.py` |

As malhas são convertidas de npz para OBJ (coordenadas com 17 dígitos significativos, `%.17g`, o que preserva os valores em double) na primeira vez que o par roda. A decimação lê o OBJ de A. Cada par fica em `obj/<benchmark>_<id>/` com `A.obj`, `B.obj` e `faces.json` (número de faces de A e B).

### 3.3 Onde os dados ficam

Em `meshes/thingi10k/` na raiz do repositório (~18 GB, ignorado pelo git), ou na pasta indicada pela variável de ambiente `THINGI10K_DATA`:

```
meshes/thingi10k/
  archives/   os dois .tar.gz baixados
  meta/       CSVs de metadados
  npz/        npz extraídos (só os sorteados)
  tetwild/    npz TetWild extraídos (só os sorteados)
  obj/        pares convertidos: <benchmark>_<id>/{A.obj,B.obj,faces.json}
```

O `bench.py` apagaria os OBJ de pares concluídos se o disco ficasse com menos de 8 GB livres; isso nunca aconteceu, e os 2000 pares estão em disco.

## 4. Amostragem (`bench.py preparar`)

O sorteio foi feito uma única vez (`manifesto.json`); o script se recusa a refazê-lo.

1. **Pool.**
   - tetwild: modelos com metadados nas duas versões, presentes nos dois arquivos npz e com ≥ 1 face. Pool de **9975**.
   - decim: modelos presentes no npz original com ≥ 2 faces. Pool de **9994**.
2. **Estratos:** quartis do número de faces de A no pool.
   - Limites no tetwild: 1100, 4562 e 21855 faces.
   - Limites no decim: 1102,5, 4580 e 22051 faces.
3. **Pesos:** 1, 1, 1 e 2 por quartil. O quartil superior recebe o dobro, porque é onde a diferença de memória entre os motores aparece.
4. **Candidatos.** Em cada quartil, os modelos são embaralhados com um gerador por benchmark (`SeedSequence([2026, índice do benchmark])`).
   - O tamanho máximo da amostra é N = 1000; com folga de 15%, isso dá 230 candidatos por quartil e 460 no superior.
   - A posição no embaralhamento (`rank`) define a ordem de entrada.
5. **Validação** de cada npz sorteado (A, e também B no tetwild). Exclui o par se o arquivo estiver ausente ou ilegível, ou se a malha tiver:
   - vértices inválidos;
   - faces que não sejam triângulos (malha mista);
   - nenhuma face;
   - coordenadas NaN/Inf;
   - índices fora do intervalo;
   - todas as faces degeneradas.

   Exclusões, registradas em `exclusoes.csv`:
   - tetwild: 17 por B com vértices inválidos e 1 por faces de 4 vértices;
   - decim: 1 por faces de 4 vértices.
6. **Reposição.** A seleção de cada fase pega os candidatos **válidos** na ordem de `rank`, então um excluído é substituído pelo próximo sorteado do mesmo quartil. Uma falha do Blender durante a execução excluiria o par sem reposição; não houve nenhuma.
7. **Piloto:** os 25 primeiros candidatos válidos de cada quartil, ou seja, 100 pares por benchmark. Como são os primeiros na ordem, entram também na amostra principal.

## 5. Fases

| Fase | Subcomando | O que roda | Pares | Período |
|:--|:--|:--|--:|:--|
| 1. Piloto | `piloto` | Bateria A, repetição 1, 3 motores | 200 (100 por benchmark) | 2026-11-28 22:46 – 23:24 |
| Estimativa | `estimar --N 1000` | Nada roda; estima a duração das fases 2 e 3 a partir do piloto e grava `manifesto_fase2.json` | — | 2026-11-28 23:35 |
| 2. Amostra principal | `fase2` | Baterias A e B, repetição 1, 3 motores. Pares do piloto: só a B | 2000 (1000 por benchmark) | 2026-11-28 23:35 – 2026-11-29 10:50 |
| 3. Repetições | `fase3` | Bateria A, repetições 2 e 3, 3 motores | 150 | 2026-11-29 10:52 – 18:59 |

- **Fase 2.** N = 1000 por benchmark, o máximo previsto no script; a estimativa para esse N (22,6 h) cabia no orçamento de 48 h. A duração real das fases 2 e 3 foi de ~19,4 h. Por quartil: 200, 200, 200 e 400 pares.
  - A ordem alterna tetwild e decim, para os dois benchmarks avançarem juntos.
- **Fase 3.** Os **150 pares com a baseline mais lenta** na Bateria A, repetição 1, entre os que terminaram em ≥ 1 s. O mais rápido deles levou 5,26 s; 97 são decim e 53 tetwild.
  - Lista em `manifesto_fase3.json`. Não é uma amostra representativa: serve para medir a variação entre repetições nos casos difíceis.

**Execução de um par** (`rodar_par`):
- As malhas são geradas (ou reaproveitadas).
- Para cada combinação de bateria e repetição, os três motores rodam **um de cada vez**, sempre na ordem best_first, idastar_fixed, idastar_bisection.
- Na Fase 2, um par novo roda a Bateria A inteira e depois a B.

**Gravação e retomada:**
- Cada execução é uma linha acrescentada a `resultados.csv`, com `fsync`.
- Uma combinação (benchmark, par, motor, bateria, repetição) que já está no CSV é pulada. Por isso `bench.py retomar` continua de onde parou.
- A cada 50 pares, um commit automático (`chore(bench): checkpoint ...`) guarda o CSV no git.
- `ESTADO.md` é reescrito a cada par no piloto e a cada 10 pares nas fases 2 e 3.
- Os commits de piloto repetidos às 23:35 vêm do `retomar` passando de novo pelo piloto já concluído: não houve segunda execução.

## 6. Baterias de memória

| Bateria | Limite | Como é aplicado | Onde roda |
|:--|:--|:--|:--|
| **A** | Nenhum | — | Todos os pares (rep. 1); os 150 da Fase 3 (reps. 2 e 3) |
| **B** | 200 MiB de **memória virtual** | `setrlimit(RLIMIT_AS)` no processo filho, antes do `exec` (`run_suite.py`) | Todos os pares, rep. 1 |
| **C** | 200 MiB de **memória real** | `systemd-run --user --scope -p MemoryMax=200M -p MemorySwapMax=0 -p OOMPolicy=continue` (cgroup v2, sem swap) | Só os 435 pares com algum OOM na B (etapa R2, seção 8) |

A Bateria B foi a planejada. A C foi acrescentada depois, porque `RLIMIT_AS` limita o espaço de endereçamento (tudo o que o processo reservou) e não a memória ocupada:
- a baseline reserva vetores 16× maiores que a malha (`src/BestFirstEngine.cpp`) e os duplica com `conservativeResize`;
- isso estoura o limite virtual com bem menos de 200 MB ocupados.

A C não precisa rodar nos pares que passaram na B: se um processo cabe em 200 MiB de memória virtual, cabe em 200 MiB de memória real.

## 7. Medições e classificação

### 7.1 Tempo

- **Total** (`wall_time_ms`): tempo de parede do processo, medido por quem o lançou. Inclui o início do processo, a leitura das malhas e a construção da BVH. Tem um piso de ~10 ms.
- **Busca** (`bound_time_ms`): impresso pelo binário, cobre só a busca. É o que mede o custo do motor.
- `bvh_time_ms`: construção da BVH, comum aos motores.

### 7.2 Memória (pico de RSS)

- **Fases 1–3:** um thread (`ProcStatusSampler`) lê `/proc/<pid>/status` a cada 10 ms e guarda o maior `VmHWM` (pico mantido pelo kernel) ou `VmRSS`.
  - Nas execuções longas o valor é confiável.
  - Nas que duram menos de ~20 ms, a leitura pega só o processo recém-criado (~0,4 MB). Essas foram refeitas na etapa R1.
- **Recuperação (seção 8):** o binário roda sob `build/medir_rss` (fonte em `medir_rss.c`), um wrapper em C que faz `fork`/`exec` e lê o pico exato com `wait4()` (`ru_maxrss`), sem amostragem.
  - Na Bateria C, o wrapper também grava `oom_kill` (`memory.events`) e `memory.peak` do cgroup.
- **Unidade:** as colunas `*_mb` e os limites de 200 "MB" estão em **MiB** (kB/1024 e 200·1024² bytes).

### 7.3 Status

| Status | Fases 1–3 (`run_timed_profile`) | Recuperação (`recuperar.py`) |
|:--|:--|:--|
| `TIMEOUT` | Passou do tempo máximo; o processo é morto | Igual (mata o grupo de processos) |
| `OK` | Código de saída 1 e `lower`/`upper_max` na saída | Igual |
| `OOM` | Sob limite, saída ≠ 1 **e** (`bad_alloc`, `Cannot allocate memory`, morte por sinal **ou** RSS ≥ 70% do limite) | Sob limite, saída ≠ 1 **e** (`oom_kill` > 0 no cgroup **ou** `bad_alloc`) |
| `ERROR` | Os demais casos | Os demais casos |

O critério das fases 1–3 conta como OOM qualquer morte por sinal sob limite. Entre elas estão execuções que terminaram com `terminate called without an active exception`, cuja causa não foi confirmada.

### 7.4 Paridade (`check_parity`, em `run_suite.py`)

Cada execução do IDA\* é comparada com a baseline do mesmo par:

| Paridade | Critério |
|:--|:--|
| `EXACT MATCH` | `lower` e `upper_max` iguais aos da baseline com diferença < 1e-8 |
| `CONVERGED` | Os intervalos [lower, upper_max] se sobrepõem e o intervalo do IDA\* tem largura ≤ ε·dA |
| `DIVERGENCE` | Qualquer outro caso; indicaria erro no IDA\* |
| `OK (No Base)` | A baseline não terminou (sem referência) |

- **Base de comparação:** nas fases 1–3, a baseline da mesma bateria e repetição. Na recuperação, sempre a baseline da Bateria A (sem limite), porque o resultado é determinístico.
- **Resultado:** não houve nenhuma divergência.

## 8. Recuperação das medições inválidas (`recuperar.py`)

A análise mostrou três problemas de **medição**: a distância calculada estava correta. Em vez de refazer a bateria inteira (~20 h), `recuperar.py` refaz só as execuções afetadas, com as mesmas malhas em disco, e grava em `recuperacao.csv` (`resultados.csv` não é alterado). O formato é o mesmo: append, `fsync` e retomada.

| Etapa | Pares | Motores | Bateria / limite | O que corrige | Período |
|:--|--:|:--|:--|:--|:--|
| **R1** | 120 com alguma execução de < 20 ms ou RSS ≤ 1 MB na A | os 3 | A, 180 s | Pico de RSS não medido nas execuções curtas | 2026-11-29 20:27 |
| **calib** | 30 sorteados (semente 2026) entre os pares com os 3 motores OK, baseline entre 0,2 e 3 s, fora da R1 | os 3 | A, 180 s | Verifica se o `wait4()` concorda com o amostrador antigo nas execuções longas | 2026-11-29 20:27 – 20:29 |
| **R2** | 435 com algum OOM na B, dos mais leves para os mais pesados | os 3 | C, 180 s | OOMs da B causados por memória virtual | 2026-11-29 20:29 – 2026-11-30 01:04 |
| **R3** | 8 em que só o fixed estourou 180 s na A | só fixed | A, **900 s** | Tempo real do fixed (antes, só um limite inferior) | 2026-11-30 01:08 – 01:40 |

- **Ordem:** as etapas rodaram uma de cada vez, sem nada em paralelo, porque os tempos da R3 entram na análise.
- **Campo `igual_original`:** em cada reexecução da Bateria A, indica se `lower` e `upper_max` reproduziram os da execução original (|Δ| < 1e-12). Isso confirma que as malhas e o binário são os mesmos.
- **Campo `paridade`:** é calculado contra a baseline da Bateria A.

## 9. Análise (`relatorio.py`)

`relatorio.py` lê `resultados.csv` e `recuperacao.csv` e gera `RELATORIO.md`. As regras principais:

- **Comparações de memória e tempo:** usam a Bateria A, repetição 1, no conjunto de pares em que **os três motores** terminaram OK e tiveram o RSS medido. Nos pares da R1, o RSS e o tempo total vêm da reexecução.
- **Razões:** IDA\*/baseline por par, resumidas por mediana [Q1; Q3].
- **Faixas:** os pares são agrupados pelo número de triângulos subdivididos **pela baseline**: < 1e3, 1e3–1e4, 1e4–1e5 e > 1e5.
- **Fase 3:**
  - o tempo de cada par é a média das 3 repetições;
  - o fixed é apresentado de três formas: só os pares completos, com os timeouts contados como 180 s (limite inferior) e com os tempos da R3;
  - o coeficiente de variação mede a estabilidade entre repetições.
- **Pares excluídos:** o par em que os três motores estouram o tempo fica fora de todas as comparações.
- **Baterias B e C:** são comparadas entre si e com o critério "RSS > 200 MiB na Bateria A ou sem resultado".

## 10. Arquivos desta pasta

| Arquivo | Conteúdo |
|:--|:--|
| `bench.py` | Preparação, fases 1–3 e estimativa |
| `recuperar.py`, `medir_rss.c` | Recuperação (seção 8) e o wrapper de medição de RSS |
| `relatorio.py` | Gera `RELATORIO.md` |
| `manifesto.json` | Semente, procedimento, origem, pools, quartis e candidatos (com exclusões e marca de piloto) |
| `manifesto_fase2.json` | N escolhido, conta da estimativa e lista de pares da Fase 2 |
| `manifesto_fase3.json` | Os 150 pares da Fase 3, com o tempo da baseline |
| `exclusoes.csv` | Pares excluídos e motivo |
| `resultados.csv` | Uma linha por execução das fases 1–3 (benchmark, par, fase, bateria, repetição, motor, status, paridade, RSS, tempos, faces, subdivisões, passadas do IDA\*, limites, erro) |
| `recuperacao.csv` | Uma linha por execução da recuperação (mesmos campos e mais `etapa`, `igual_original`, `cgroup_peak_mb`, `oom_kill` e `timeout_s`) |
| `log.txt`, `recuperacao_log.txt` | Logs de execução |
| `AMBIENTE.md` | Hardware, sistema e versões no início da bateria |
| `ESTADO.md` | Situação atual e comandos de retomada |
| `RELATORIO.md` | Resultados |

## 11. Como reproduzir

A partir da raiz do repositório, com o binário compilado em `build/` e o ambiente Python em `.venv`:

1. Coloque os dois `.tar.gz` em `meshes/thingi10k/archives/` e os CSVs de metadados em `meshes/thingi10k/meta/` (seção 3.1), ou defina `THINGI10K_DATA`.
2. Sorteie, valide e extraia:
   ```
   .venv/bin/python benchmarks/thingi10k/bench.py preparar
   ```
3. Rode o piloto e a estimativa:
   ```
   .venv/bin/python benchmarks/thingi10k/bench.py piloto
   .venv/bin/python benchmarks/thingi10k/bench.py estimar --N 1000
   ```
4. Rode as fases 2 e 3 (retomável; também roda o piloto se faltar algo):
   ```
   .venv/bin/python benchmarks/thingi10k/bench.py retomar
   ```
5. Rode a recuperação (precisa de `gcc` para compilar `medir_rss` e de `systemd-run --user` com cgroup v2):
   ```
   cd benchmarks/thingi10k
   ../../.venv/bin/python recuperar.py todas
   ```
6. Gere o relatório:
   ```
   ../../.venv/bin/python relatorio.py
   ```

O sorteio é determinístico (semente 2026), mas a decimação depende da versão do Blender (5.3.0 aqui) e os tempos dependem da máquina.

## 12. Limitações do procedimento

- **Repetições:** uma por par nas Baterias A e B; só os 150 pares mais lentos têm 3.
- **Ordem dos motores:** é fixa (baseline sempre primeiro). Um efeito de cache a favor dos motores seguintes não foi avaliado.
- **Execuções curtas:** em pares que rodam em menos de ~20 ms, nem o tempo nem o RSS do amostrador são resolvidos. A R1 corrige o RSS; o tempo dessas execuções continua dominado pelo custo fixo do processo.
- **Bateria B:** `RLIMIT_AS` mede memória virtual, o que superestima as falhas da baseline. A Bateria C corrige isso nos pares afetados.
- **Faces de 4 vértices:** os npz do Thingi10K já vêm triangulados, então malhas originalmente com faces de 4 vértices que o dataset triangulou não são detectáveis. As que ainda tinham faces de 4 vértices foram excluídas.
- **Amostra:** é um subconjunto (1000 por benchmark) dos ~9,9 mil pares disponíveis e não reproduz o filtro de tempo do artigo original.
