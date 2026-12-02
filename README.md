# Otimização do Consumo de Memória no Cálculo da Distância de Pompeiu-Hausdorff com IDA*

Projeto de pesquisa da disciplina de Computação Gráfica (2026/2) do Bacharelado em Ciência da Computação do IFNMG, Campus Montes Claros.

- **Equipe:** Matheus Antunes Freire, Stefano Lopes Delgado e Pedro Bazzarella Pereira
- **Professor coordenador:** Wagner Ferreira de Barros
- **Artigo da equipe:** [`paper/artigo.pdf`](paper/artigo.pdf) (fontes LaTeX em [`paper/`](paper/))

Este repositório parte do código público de Sacht e Jacobson para o cálculo certificado da distância de Pompeiu-Hausdorff entre sopas de triângulos. Ele substitui a busca *best-first* original por uma busca de aprofundamento iterativo com ramificação e poda (IDA\*) e compara as duas buscas quanto à memória e ao tempo.

## Sumário

1. [Artigo-base](#artigo-base)
2. [Questão investigada](#questão-investigada)
3. [O que foi modificado](#o-que-foi-modificado)
4. [Principais resultados](#principais-resultados)
5. [Estrutura do repositório](#estrutura-do-repositório)
6. [Dependências](#dependências)
7. [Compilação e testes](#compilação-e-testes)
8. [Uso do executável](#uso-do-executável)
9. [Reprodução dos experimentos](#reprodução-dos-experimentos)
10. [Artigo em LaTeX](#artigo-em-latex)
11. [Uso de ferramentas de IA](#uso-de-ferramentas-de-ia)
12. [Licença e créditos](#licença-e-créditos)

## Artigo-base

> L. Sacht e A. Jacobson. *Cascading upper bounds for triangle soup Pompeiu-Hausdorff distance*. Computer Graphics Forum (Symposium on Geometry Processing), 2024. DOI: [10.1111/cgf.15129](https://doi.org/10.1111/cgf.15129).
> Código original: <https://github.com/leokollersacht/pompeiu_hausdorff>

A distância de Pompeiu-Hausdorff unilateral $h(A,B) = \max_{p \in A} \min_{q \in B} \lVert p - q \rVert$ é a maior distância de um ponto de $A$ até $B$. Ela é usada para validar simplificação, remalhamento e geração de malhas. O método de referência devolve um intervalo certificado $[l, u_{\max}]$, com $l \le h(A,B) \le u_{\max}$ e $(u_{\max} - l)/d_A \le \varepsilon$, em que $d_A$ é a diagonal da caixa envolvente de $A$. Para isso, ele combina:

- *branch and bound* sobre os triângulos de $A$, com subdivisão 1-para-4 pelos pontos médios das arestas;
- uma cascata de cotas superiores ($u_0$ a $u_4$) de custo crescente, que descarta um triângulo assim que alguma cota fica abaixo de $l$;
- uma árvore AABB sobre $B$ (libigl) para as consultas de ponto mais próximo;
- uma busca *best-first*, com uma fila de prioridade global ordenada pela cota superior.

## Questão investigada

Na implementação original, a fila guarda todos os triângulos ativos, e os vetores aumentados guardam todos os vértices e faces gerados pela subdivisão, inclusive os já descartados. A memória cresce com o total de subdivisões e chega a vários GiB em malhas densas.

> Substituir a busca *best-first* por uma busca IDA\*, com políticas de atualização de limiar e memoização em baixa profundidade, reduz o pico de memória mantendo a garantia de tolerância? Qual é o custo em tempo?

A **baseline** é o motor `best_first`, que reproduz o algoritmo original sem alterações. A proposta é avaliada no mesmo binário, com as mesmas malhas e os mesmos parâmetros.

## O que foi modificado

Ficam inalterados a árvore AABB, a cascata de cotas, a subdivisão 1-para-4 e a garantia de tolerância. Mudam a ordem de exploração e o armazenamento dos triângulos ativos.

| Componente | Original | Este repositório |
|:--|:--|:--|
| Busca | Laço *best-first* dentro de `PompeiuHausdorff` | Interface `phd::search::DistanceSearchEngine` com dois motores intercambiáveis: `BestFirstEngine` (baseline) e `IDAStarEngine` (proposta) |
| Memória da busca | Fila global e vetores com toda a geometria gerada: $O(N)$ no total de subdivisões | Pilha de recursão: $O(d)$ na profundidade, mais uma cache rasa de tamanho fixo |
| Limiar entre passadas | — | Políticas `FixedDecay` ($\alpha = 0{,}25$), `Bisection`, `AdaptiveHistogram` e `NextBest` (regra original do IDA\*) |
| Reexpansões | — | Memoização dos níveis rasos (profundidade < 4, até 65.536 entradas, cerca de 17,6 MiB quando cheia), com chave de 64 bits por face raiz e caminho na árvore quaternária |
| Telemetria | Tempos de BVH e de busca | Também faces subdivididas, passadas do IDA\* e chamadas de cada cota ($u_0$ a $u_4$) |
| Testes | Teste Python dos *bindings* | Também o teste C++ de paridade `tests/test_idastar_parity.cpp` (via `ctest`) |
| Experimentos | — | Scripts de *profiling*, suíte preliminar e bateria Thingi10K em `benchmarks/` |

A descrição completa da proposta, com pseudocódigo, está nas Seções 3 e 4 do artigo. Os arquivos principais são `src/DistanceSearchEngine.h`, `src/BestFirstEngine.cpp`, `src/IDAStarEngine.cpp`, `src/geometric_bounds.cpp`, `src/subdivision.cpp` e `src/telemetry.cpp`.

## Principais resultados

Os números abaixo vêm da bateria Thingi10K descrita no artigo: 2.000 pares de malhas (1.000 com remalhamento TetWild e 1.000 com decimação a 50% das faces), $\varepsilon = 10^{-4}$, *timeout* de 180 s e semente 2026. Os motores avaliados foram `idastar_fixed` e `idastar_bisection`, ambos com memoização.

- **Paridade:** nenhuma divergência em relação à baseline dentro de $\varepsilon$, em nenhuma execução concluída.
- **Memória:** nos pares em que a baseline subdivide mais de $10^5$ triângulos, a razão mediana de pico de RSS IDA\*/baseline foi de 0,237 (redução de 76%). No subconjunto TetWild, a redução foi de cerca de 82%.
- **Tempo:** nessa mesma faixa, a busca ficou em mediana 1,87× mais lenta com bisseção e 2,90× mais lenta com decaimento fixo.
- **Sob 200 MiB de memória física:** as falhas por falta de memória caíram de 235 (baseline) para 10 em cada política do IDA\*. Em 9 desses 10 pares, a falha ocorreu antes do início da busca, em etapas comuns aos dois motores (leitura das malhas, construção da BVH ou cotas iniciais).
- **Caso extremo** (`tetwild_1088140`, 718.788 faces): a baseline usou 5.941 MiB em 86,9 s, e o `idastar_bisection`, 117 MiB em 169,2 s.

Razão IDA\*/baseline por faixa de subdivisões da baseline (mediana, Bateria A, $n = 1.991$ pares concluídos pelos três motores):

| Subdivisões da baseline | Pares | RSS (fixed) | Busca (fixed) | RSS (bisection) | Busca (bisection) |
|:--|--:|--:|--:|--:|--:|
| $< 10^3$ | 143 | 1,000 | 1,07 | 0,999 | 1,01 |
| $10^3$ a $10^4$ | 283 | 0,938 | 1,30 | 0,938 | 1,07 |
| $10^4$ a $10^5$ | 625 | 0,794 | 1,40 | 0,795 | 1,12 |
| $> 10^5$ | 940 | 0,237 | 2,90 | 0,237 | 1,87 |

**Limitações.** Em pares pequenos, a memória é dominada pelas malhas e pela BVH, e o IDA\* não traz ganho. A tolerância usada é quatro ordens de grandeza mais frouxa que a do artigo original ($10^{-8}$), então os resultados não devem ser extrapolados para ela. A comparação é feita contra a implementação original, que retém toda a geometria gerada; uma busca *best-first* que descartasse os triângulos podados não foi avaliada. A política de histograma adaptativo e o efeito isolado da memoização também não foram avaliados. A discussão completa está na Seção 7 do artigo.

## Estrutura do repositório

```text
.
├── main.cpp                      # CLI: lê as malhas, escolhe o motor e imprime limites e telemetria
├── CMakeLists.txt                # Biblioteca phd, executável, teste de paridade e bindings (opcional)
├── cmake/libigl.cmake            # Baixa libigl v2.5.0 (com Eigen) via FetchContent
├── src/
│   ├── DistanceSearchEngine.h    # Interface dos motores, SearchContext e IDAStarConfig
│   ├── BestFirstEngine.*         # Baseline: busca best-first original
│   ├── IDAStarEngine.*           # Proposta: IDA* com políticas de limiar e cache rasa
│   ├── geometric_bounds.*        # Cascata de cotas superiores (u0..u4)
│   ├── upper_bounds.*, kang_*, bisector_of_two_points.*   # Cotas do código original
│   ├── subdivision.*             # Subdivisão 1-para-4
│   ├── telemetry.*               # Contadores e tempos da busca
│   ├── PompeiuHausdorff.*        # Orquestração: AABB sobre B, cotas iniciais e motor
│   └── bindings.cpp              # Bindings Python (nanobind), herdados do original
├── tests/
│   ├── test_idastar_parity.cpp   # Paridade best_first × IDA* (ctest)
│   └── test.py                   # Teste dos bindings Python (original)
├── meshes/                       # Par de exemplo 107100 × 107100_sf (ver meshes/readme.txt)
├── benchmarks/
│   ├── profile_runner.py         # Executa um motor e mede pico de RSS, tempo e telemetria
│   ├── compare_engines.py        # Compara dois motores em um par de malhas
│   ├── fetch_meshes.py           # Baixa malhas de teste (suíte preliminar)
│   ├── generate_test_suite.py    # Gera pares perturbados e o manifesto test_suite.json
│   ├── run_suite.py              # Roda uma suíte em lote, com limite de memória e timeout
│   ├── suite_*.md/.csv, lucy_10gb_*   # Relatórios da suíte preliminar
│   └── thingi10k/                # Bateria Thingi10K usada no artigo
│       ├── METODOLOGIA.md        # Protocolo completo
│       ├── AMBIENTE.md           # Hardware, sistema e versões
│       ├── RELATORIO.md          # Resultados detalhados
│       ├── ESTADO.md             # Situação da bateria e comandos de retomada
│       ├── bench.py, recuperar.py, relatorio.py, medir_rss.c
│       ├── manifesto*.json, exclusoes.csv   # Sorteio, fases e exclusões
│       └── resultados.csv, recuperacao.csv  # Uma linha por execução
├── paper/
│   ├── artigo.tex, referencias.bib, artigo.pdf   # Artigo no template da disciplina
│   ├── figuras/                  # Figuras, dados .dat e fontes dos gráficos
│   └── scripts/                  # dados_artigo.py, compilar_figuras.sh, render_fig1.py
├── run_baseline.sh, run_baseline.py, baseline_output.txt   # Evidência da baseline (Checkpoint 1)
└── pyproject.toml, .github/      # Empacotamento Python e CI de wheels (original)
```

## Dependências

| Para | O que é preciso | Versão usada nos experimentos |
|:--|:--|:--|
| Compilar | Compilador C++11, CMake ≥ 3.16, `make` ou `ninja`, `git` (o CMake baixa libigl v2.5.0 e Eigen) | GCC 13.3.0, CMake 3.28.3 |
| Scripts de medição | Linux (`/proc/<pid>/status`, `getrusage`), Python ≥ 3.8 | Ubuntu 24.04.5 LTS, Python 3 |
| Suíte preliminar | `numpy`; para decimação, Blender ou `pymeshlab` | — |
| Bateria Thingi10K | `numpy`, `pandas`, Blender em `/snap/bin/blender`, `gcc` (para `medir_rss.c`), `systemd-run --user` com cgroup v2 (Bateria C), ~18 GB livres em disco | Blender 5.3.0 |
| Artigo | TeX Live com `pdflatex`, `bibtex`, `biblatex`, `pgfplots`, `newtx` | — |

O hardware e a lista completa de pacotes do ambiente Python estão em [`benchmarks/thingi10k/AMBIENTE.md`](benchmarks/thingi10k/AMBIENTE.md). Os experimentos rodaram em um Intel Core i5-12400F com 15 GiB de RAM.

Instalação das ferramentas de build:

```bash
# Ubuntu / Debian
sudo apt update && sudo apt install -y build-essential cmake git python3 python3-venv

# Arch Linux
sudo pacman -S --needed base-devel cmake git python
```

Ambiente Python para os scripts de benchmark:

```bash
python3 -m venv .venv
.venv/bin/pip install numpy pandas
```

## Compilação e testes

Na raiz do repositório:

```bash
cmake -B build -S . -DCMAKE_BUILD_TYPE=Release
cmake --build build -j"$(nproc)"
```

São gerados o executável `build/pompeiu_hausdorff` e o teste `build/test_idastar_parity`. O teste compara o `best_first` com as políticas do IDA\* em casos sintéticos (malha idêntica, cubo transladado e icosfera) e no par de exemplo, e verifica o erro quando `max_factor` é excedido. Ele leva cerca de 1,5 min:

```bash
cd build && ctest --output-on-failure
```

## Uso do executável

```bash
./build/pompeiu_hausdorff <meshA.obj> <meshB.obj> <tol> <max_factor> <normalize> [motor]
```

| Parâmetro | Significado |
|:--|:--|
| `meshA.obj`, `meshB.obj` | Malhas triangulares em OBJ. Calcula-se $h(A,B)$, de $A$ para $B$ |
| `tol` | Tolerância $\varepsilon$ entre os limites superior e inferior |
| `max_factor` | Teto de faces geradas, como múltiplo do número de faces de $A$. No IDA\*, o contador é zerado a cada passada |
| `normalize` | `1` para normalizar $\varepsilon$ pela diagonal $d_A$; `0` para tolerância absoluta |
| `motor` | Opcional; padrão `best_first` |

| Motor | Descrição | Avaliado no artigo |
|:--|:--|:--:|
| `best_first` | Baseline: busca original de Sacht e Jacobson | sim |
| `idastar_fixed` | IDA\* com decaimento fixo ($\alpha = 0{,}25$) e cache rasa | sim |
| `idastar_bisection` | IDA\* com limiar no ponto médio de $[l, U]$ e cache rasa | sim |
| `idastar` | IDA\* com histograma adaptativo e cache rasa | não |
| `idastar_nocache` | Igual a `idastar`, sem cache rasa | não |
| `idastar_next_best` | Regra original do IDA\* (próximo limiar = maior valor adiado) | não |
| `idastar_hybrid` | `idastar` com aquecimento *best-first* de até 2.000 subdivisões | não |

Exemplo com o par incluído no repositório e os parâmetros do artigo:

```bash
./build/pompeiu_hausdorff meshes/107100.obj meshes/107100_sf.obj 1e-4 1000000 1 best_first
./build/pompeiu_hausdorff meshes/107100.obj meshes/107100_sf.obj 1e-4 1000000 1 idastar_bisection
```

A saída traz `dA`, `lower`, `upper_max`, as versões normalizadas por `dA`, `bvh_time(ms)`, `bound_time(ms)`, `subdivided_faces`, `ida_iterations` e as chamadas `u0_calls` a `u4_calls`. Na máquina dos experimentos, os dois motores devolvem os mesmos limites (`lower=0.073072619899`, `upper_max=0.081406527240`); a baseline usa cerca de 115 MiB e 1,8 s, e o `idastar_bisection`, cerca de 28 MiB e 3,7 s em 10 passadas.

> Seguindo a convenção do código original, o executável retorna **1 em caso de sucesso** e 0 em caso de erro.

## Reprodução dos experimentos

Todos os comandos partem da raiz do repositório, com o projeto compilado em `build/`.

### 1. Comparação rápida em um par

`compare_engines.py` roda dois motores em processos isolados, mede pico de RSS e tempo e verifica a paridade dos limites:

```bash
python3 benchmarks/compare_engines.py \
  --mesh-a meshes/107100.obj --mesh-b meshes/107100_sf.obj \
  --tol 1e-4 --baseline-engine best_first --candidate-engine idastar_bisection \
  --output-md comparacao.md
```

Para repetir as medições de um único motor e salvar em CSV:

```bash
python3 benchmarks/profile_runner.py --engine idastar_bisection --runs 3 --output-csv results_par_exemplo.csv
```

### 2. Bateria Thingi10K (resultados do artigo)

O protocolo completo está em [`benchmarks/thingi10k/METODOLOGIA.md`](benchmarks/thingi10k/METODOLOGIA.md), e os resultados detalhados, em [`benchmarks/thingi10k/RELATORIO.md`](benchmarks/thingi10k/RELATORIO.md). Os parâmetros fixos são:

| Parâmetro | Valor |
|:--|:--|
| Comando | `build/pompeiu_hausdorff A.obj B.obj 1e-4 1000000 1 <motor>` |
| Motores | `best_first`, `idastar_fixed`, `idastar_bisection`, um de cada vez, nessa ordem |
| Amostra | 1.000 pares TetWild + 1.000 pares de decimação, estratificados por quartil de faces de $A$ (peso 2 no quartil superior) |
| Semente | 2026 (`SeedSequence([2026, índice do benchmark])`) |
| Dados | Thingi10K v1.5.0 no Hugging Face (variante npz), decimação a 50% no Blender 5.3.0 |
| *Timeout* | 180 s por execução (900 s na reexecução R3) |
| Baterias de memória | A: sem limite; B: 200 MiB de memória virtual (`RLIMIT_AS`); C: 200 MiB de memória física (cgroup v2, sem swap) |
| Repetições | 1 por par; 3 nos 150 pares mais lentos da baseline (Fase 3) |

**Regenerar o relatório e os números do artigo a partir dos dados gravados.** Os CSVs com todas as execuções já estão no repositório, então não é preciso rodar a bateria de novo:

```bash
.venv/bin/python benchmarks/thingi10k/relatorio.py   # reescreve benchmarks/thingi10k/RELATORIO.md
python3 paper/scripts/dados_artigo.py                # grava os .dat em paper/figuras/ e imprime os números das tabelas
bash paper/scripts/compilar_figuras.sh               # compila os gráficos de dispersão em PDF
```

**Rodar a bateria do zero** (cerca de 20 h para as Fases 1 a 3 e 5 h para a recuperação, na máquina dos experimentos):

1. Baixe para `meshes/thingi10k/archives/` os arquivos [`Thingi10K_npz.tar.gz`](https://huggingface.co/datasets/Thingi10K/Thingi10K/resolve/v1.5.0/Thingi10K_npz.tar.gz) e [`Thingi10K_tetwild_npz.tar.gz`](https://huggingface.co/datasets/Thingi10K/Thingi10K/resolve/v1.5.0/Thingi10K_tetwild_npz.tar.gz), e para `meshes/thingi10k/meta/` os CSVs `geometry_data.csv` e `tetwild_geometry_data.csv` da pasta `metadata/` do mesmo repositório. Outra pasta pode ser indicada com a variável `THINGI10K_DATA`.
2. Sorteie, valide e extraia os pares, rode o piloto e as fases principais:

   ```bash
   .venv/bin/python benchmarks/thingi10k/bench.py preparar
   .venv/bin/python benchmarks/thingi10k/bench.py piloto
   .venv/bin/python benchmarks/thingi10k/bench.py estimar --N 1000
   .venv/bin/python benchmarks/thingi10k/bench.py retomar     # Fases 2 e 3; retomável
   ```

3. Refaça as medições inválidas (RSS exato com `wait4()`, Bateria C com memória física e *timeouts* do `idastar_fixed` com 900 s), e depois gere o relatório:

   ```bash
   cd benchmarks/thingi10k
   ../../.venv/bin/python recuperar.py todas
   ../../.venv/bin/python relatorio.py
   ```

O sorteio é determinístico. A decimação depende da versão do Blender, e os tempos dependem da máquina.

### 3. Suíte preliminar

Antes da bateria Thingi10K, a equipe usou uma suíte própria para desenvolver e calibrar o IDA\*. O manifesto `benchmarks/test_suite.json` tem 180 pares gerados a partir de malhas de teste com ruído, suavização, quantização, sopa de triângulos e decimação (semente 42), e os relatórios em `benchmarks/suite_*.md` e `benchmarks/lucy_10gb_report.md` cobrem subconjuntos desses pares. Para refazê-la, por exemplo com 40 pares estratificados por categoria:

```bash
python3 benchmarks/fetch_meshes.py                     # baixa as malhas em meshes/
.venv/bin/python benchmarks/generate_test_suite.py     # gera meshes/generated/ e benchmarks/test_suite.json
python3 benchmarks/run_suite.py \
  --engines best_first idastar_fixed idastar_bisection \
  --max-pairs 40 --stratified --memory-limit-mb 200 --timeout 20 \
  --output-csv suite.csv --output-md suite.md
```

Esses resultados são exploratórios. O limite de memória dessa suíte (`RLIMIT_AS`) conta memória virtual e superestima as falhas da baseline (ver Seção 6 de `METODOLOGIA.md`), e as conclusões do artigo se baseiam apenas na bateria Thingi10K.

### 4. Figura 1 do artigo

A figura do par `tetwild_1088140` é renderizada no Blender (Workbench, câmeras fixas):

```bash
blender -b -P paper/scripts/render_fig1.py -- meshes/thingi10k/obj/tetwild_1088140 paper/figuras
```

## Artigo em LaTeX

O artigo usa o template oficial da disciplina (duas colunas, corpo em 9 pt). As fontes estão em `paper/`:

```bash
cd paper
pdflatex artigo.tex
bibtex artigo
pdflatex artigo.tex
pdflatex artigo.tex
```

Os gráficos de dispersão (`figuras/grafico_*.pdf`) são compilados à parte por `scripts/compilar_figuras.sh`, porque juntos somam cerca de 10 mil pontos e estouram a memória do `pdflatex` se ficarem dentro de `artigo.tex`. As orientações do template estão em `paper/ORIENTACOES.md` e `paper/README_TEMPLATE.txt`.

## Uso de ferramentas de IA

A equipe usou ferramentas de IA como apoio em partes do desenvolvimento:

- **Claude Code** (Anthropic) e **Gemini / Antigravity** (Google).
- **Código C++:** apoio na refatoração da busca em motores, na implementação e depuração do `IDAStarEngine` e no teste de paridade.
- **Benchmarks e automação:** apoio na escrita dos scripts de *profiling*, da suíte preliminar e da bateria Thingi10K, e na geração de relatórios e tabelas.
- **Artigo:** apoio na redação e revisão do texto e na montagem de tabelas, gráficos e do script da figura no Blender.

A proposta, as decisões de metodologia e a análise dos resultados foram definidas pela equipe. Todo código e texto sugeridos foram revisados, testados e ajustados antes de entrar no repositório. A correção do IDA\* é verificada pelo teste de paridade e pela comparação dos limites com a baseline em todas as execuções da bateria, e os números do artigo são gerados por script a partir dos CSVs gravados. As ferramentas de IA não foram usadas como fonte bibliográfica.

## Licença e créditos

O núcleo do método (cascata de cotas, construção da AABB, subdivisão e busca *best-first*) é de Leonardo Sacht e Alec Jacobson, distribuído sob a Mozilla Public License 2.0. Este repositório mantém a mesma licença ([`LICENSE`](LICENSE)). O par de exemplo em `meshes/` vem do Thingi10K e do conjunto de saídas do TetWild (ver `meshes/readme.txt`).

Ao usar este trabalho, cite também o artigo original:

```bibtex
@article{sacht2024cascading,
  title   = {Cascading upper bounds for triangle soup Pompeiu-Hausdorff distance},
  author  = {Sacht, Leonardo and Jacobson, Alec},
  journal = {Computer Graphics Forum},
  year    = {2024},
  doi     = {10.1111/cgf.15129}
}
```
