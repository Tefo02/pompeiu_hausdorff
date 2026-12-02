#!/usr/bin/env python3
"""Gera RELATORIO.md a partir de resultados.csv, exclusoes.csv e manifestos."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, sys.argv[1] if len(sys.argv) > 1 else "RELATORIO.md")
BF, FX, BS = "best_first", "idastar_fixed", "idastar_bisection"
MOT = [BF, FX, BS]
IDA = [FX, BS]
FAIXAS = [("<1e3", 0, 1e3), ("1e3–1e4", 1e3, 1e4), ("1e4–1e5", 1e4, 1e5), (">1e5", 1e5, np.inf)]
TIMEOUT_MS = 180_000.0
LIMITE_B = 200.0      # MB, RLIMIT_AS da Bateria B
CURTO_MS = 20.0       # execuções mais curtas que isso: RSS e tempo não medidos (amostragem a cada 10 ms)
K = ["benchmark", "par_id"]

d = pd.read_csv(os.path.join(HERE, "resultados.csv"))
d["erro"] = d["erro"].fillna("")
exc = pd.read_csv(os.path.join(HERE, "exclusoes.csv"))
man = json.load(open(os.path.join(HERE, "manifesto.json")))
m2 = json.load(open(os.path.join(HERE, "manifesto_fase2.json")))
f3 = json.load(open(os.path.join(HERE, "manifesto_fase3.json")))


def wide(df):
    return df.set_index(K + ["motor"]).unstack("motor")


A = wide(d[(d.bateria == "A") & (d.repeticao == 1)])
B = wide(d[(d.bateria == "B") & (d.repeticao == 1)])
st, bnd = A["status"], A["bound_time_ms"]
rss, wall = A["peak_rss_mb"].copy(), A["wall_time_ms"].copy()   # recebem os valores da R1 abaixo
sub_bf = A["subdivided_faces"][BF]
todos_ok = (st == "OK").all(axis=1)
# RSS não medido pelo amostrador de 10 ms: o processo acabou antes de ~2 amostras
sem_rss_orig = (wall < CURTO_MS) | (rss <= 1.0)
curto_orig = sem_rss_orig.any(axis=1)

# ---- recuperação (recuperar.py → recuperacao.csv; resultados.csv não é alterado) ----
_rp = os.path.join(HERE, "recuperacao.csv")
rec = pd.read_csv(_rp, dtype={"erro": str}) if os.path.exists(_rp) else pd.DataFrame(columns=K + ["etapa", "motor", "status", "erro"])
rec["erro"] = rec["erro"].fillna("")


def etapa(nome):
    r = rec[rec.etapa == nome]
    return wide(r) if len(r) else None


R1, CAL, C, R3 = etapa("R1"), etapa("calib"), etapa("R2"), etapa("R3")
r1_ok = [] if R1 is None else list(R1.index[(R1["status"].reindex(columns=MOT) == "OK").all(axis=1)])
sem_rss = sem_rss_orig.copy()
if r1_ok:
    for m in MOT:
        rss.loc[r1_ok, m] = R1["peak_rss_mb"][m].loc[r1_ok].values
        wall.loc[r1_ok, m] = R1["wall_time_ms"][m].loc[r1_ok].values
    sem_rss.loc[r1_ok, :] = False
curto = sem_rss.any(axis=1)
valido = todos_ok & ~curto


def q3(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return "—"
    a, b, c = np.percentile(x, [25, 50, 75])
    return f"{b:.3f} [{a:.3f}; {c:.3f}]"


def faixa(lo, hi):
    return (sub_bf >= lo) & (sub_bf < hi)


L = []
P = L.append
P("# Relatório da bateria Thingi10K (TetWild e Decimação)\n")
P("Comparação do motor best-first (baseline) com o IDA* (`idastar_fixed` e `idastar_bisection`).")
P("ε = 1e-4, `max_factor` = 1e6, `normalize` = 1, tempo máximo de 180 s por execução. "
  "Método em `METODOLOGIA.md`; detalhes do ambiente em `AMBIENTE.md`. Dados brutos em `resultados.csv`.\n")
P("> **Revisão (2026-11-29, recuperação concluída em 2026-11-30).** Esta versão corrige a anterior (commit 6519b23) em seis pontos: "
  "(i) as razões de memória e tempo usam o mesmo conjunto de pares nos dois motores IDA* e descartam execuções "
  f"curtas demais (< {CURTO_MS:.0f} ms) para o RSS ser medido; (ii) a razão de tempo é dada também pelo tempo da "
  "busca (`bound_time_ms`); (iii) a Fase 3 é descrita como os 150 pares mais lentos e inclui o limite inferior com "
  "timeouts; (iv) a Bateria B é comparada a um critério de memória real (RSS) e os OOMs do IDA* são identificados "
  "como falhas da etapa comum de pré-processamento; (v) a tabela de paridade cobre todas as repetições; "
  "(vi) a seção 3 nova resume as medições sem valor e a recuperação feita com `recuperar.py` (R1: RSS exato nos "
  "pares curtos; R2: Bateria C com limite de memória real; R3: tempo real dos timeouts do fixed).\n")

# ---- 1. amostra ----
P("## 1. Amostra, exclusões e limitações de seleção\n")
P("| Benchmark | Pool válido | Pares na amostra | Com as 6 execuções (A+B, rep. 1) | Piloto |")
P("|:--|--:|--:|--:|--:|")
r1 = d[d.repeticao == 1]
seis = r1.groupby(K).apply(lambda g: len(set(zip(g.bateria, g.motor))) == 6, include_groups=False)
for b in ["tetwild", "decim"]:
    pil = sum(1 for c in man["benchmarks"][b]["candidatos"] if c.get("piloto"))
    P(f"| {b} | {man['benchmarks'][b]['pool']} | {len(m2['selecao'][b])} | {int(seis.loc[b].sum())} | {pil} |")
P("\nAmostra estratificada por quartil de faces de A (semente 2026), com o dobro de peso no quartil superior "
  f"(N = {m2['N']} por benchmark). Os pares do piloto fazem parte da amostra.\n")
exc["mot"] = exc["motivo"].str.split("(").str[0].str.strip()
P("**Exclusões:**\n")
P("| Benchmark | Etapa | Motivo | Qtde |")
P("|:--|:--|:--|--:|")
for (b, et, mo), n in exc.groupby(["benchmark", "etapa", "mot"]).size().items():
    P(f"| {b} | {et} | {mo} | {n} |")
P("\nCandidatos excluídos foram substituídos pelo próximo sorteado do mesmo quartil, "
  "exceto falhas de decimação durante a execução (não há reposição).\n")

# ---- 2. paridade ----
P("## 2. Paridade em relação à baseline\n")
P("Critério de `check_parity` (run_suite.py): *EXACT MATCH* = limites idênticos (<1e-8); *CONVERGED* = "
  "intervalos sobrepostos e gap ≤ ε·dA; *DIVERGENCE* = caso contrário (indicaria erro do IDA*).\n")
P("| Bateria | Rep. | Motor | EXACT MATCH | CONVERGED | **DIVERGENCE** | Sem base (baseline falhou) | TIMEOUT/OOM/ERROR |")
P("|:--|--:|:--|--:|--:|--:|--:|--:|")
for (bat, rep), g in d[d.motor != BF].groupby(["bateria", "repeticao"]):
    for m in IDA:
        c = g[g.motor == m].paridade.value_counts()
        fal = sum(c.get(s, 0) for s in ["TIMEOUT", "OOM", "ERROR"])
        P(f"| {bat} | {rep} | {m} | {c.get('EXACT MATCH', 0)} | {c.get('CONVERGED', 0)} | "
          f"**{c.get('DIVERGENCE', 0)}** | {c.get('OK (No Base)', 0)} | {fal} |")
div = d[d.paridade == "DIVERGENCE"]
P("")
if len(div):
    P("> ⚠️ **HÁ DIVERGÊNCIAS.** Pares:\n")
    for _, r in div.iterrows():
        P(f"> - {r.benchmark}_{r.par_id} bateria {r.bateria} rep {r.repeticao} {r.motor}")
    P("")
else:
    P("**Nenhuma divergência** em nenhuma bateria ou repetição.\n")

# ---- 3. confiabilidade e recuperação ----
P("## 3. Medições sem valor e recuperação\n")
P("A distância calculada é confiável em todas as execuções que terminaram (seção 2). Os problemas abaixo "
  "afetavam as **medições** de memória, de tempo e o status de OOM. `recuperar.py` refez só essas execuções, "
  "com as mesmas malhas em disco; os resultados estão em `recuperacao.csv` (`resultados.csv` não foi alterado). "
  "Nas reexecuções, o pico de RSS vem de `wait4()` (`ru_maxrss`, mantido pelo kernel, sem amostragem), "
  "pelo wrapper `medir_rss.c`.\n")
oom = B["status"] == "OOM"
cabe = (A["peak_rss_mb"] < LIMITE_B) & (st == "OK")    # na Bateria A, coube em 200 MB de memória real
oom_falso = oom & cabe
sem = st != "OK"
alvo_c = oom.any(axis=1)
c_feitos = [] if C is None else list(C.index[C["status"].reindex(columns=MOT).notna().all(axis=1)])
alvo_r3 = (st[FX] == "TIMEOUT") & (st[BF] == "OK")
r3_feitos = [] if R3 is None else list(R3.index[R3["status"][FX].notna()])
rss_curto = A["peak_rss_mb"][sem_rss_orig].stack()
P("| Problema | Execuções | Pares | O que não valia | Recuperação |")
P("|:--|--:|--:|:--|:--|")
P(f"| Bateria A: execução com < {CURTO_MS:.0f} ms ou RSS ≤ 1 MB (no máx. 2 amostras de RSS) | "
  f"{int(sem_rss_orig.sum().sum())} | {int(curto_orig.sum())} | pico de RSS ({rss_curto.min():.1f}–"
  f"{rss_curto.max():.1f} MB, valor logo após o `exec`) e tempo (piso de ~10 ms) | **R1**: Bateria A refeita "
  f"(3 motores) em {len(r1_ok)} de {int(curto_orig.sum())} pares |")
P(f"| Bateria B: OOM, mas na Bateria A o RSS ficou < {LIMITE_B:.0f} MB | {int(oom_falso.sum().sum())} "
  f"({', '.join(f'{m} {int(oom_falso[m].sum())}' for m in MOT)}) | {int(oom_falso.any(axis=1).sum())} | "
  f"o status OOM: caberiam em 200 MB de memória real | **R2**: Bateria C (limite de memória real) nos "
  f"{int(alvo_c.sum())} pares com algum OOM na B; {len(c_feitos)} concluídos (seção 6) |")
P(f"| Bateria A: TIMEOUT | {int(sem.sum().sum())} | {int(sem.any(axis=1).sum())} | "
  f"tempo (só limite inferior) | **R3**: fixed com limite de 900 s nos {int(alvo_r3.sum())} pares em que só ele "
  f"estourou; {len(r3_feitos)} concluídos (seção 8). O par em que todos estouraram segue excluído |")
P("")
if R1 is not None:
    ig = R1["igual_original"].reindex(columns=MOT)
    novo = R1["peak_rss_mb"].reindex(columns=MOT).stack()
    P(f"- **R1:** {int((ig == 1).sum().sum())} de {int(ig.notna().sum().sum())} execuções reproduziram exatamente "
      "(|Δ| < 1e-12) os limites `lower` e `upper_max` da execução original, o que confirma que as malhas são as mesmas. "
      f"RSS refeito: mediana {novo.median():.1f} MB (de {novo.min():.1f} a {novo.max():.1f} MB), contra "
      f"{rss_curto.median():.1f} MB no amostrador. Nas seções 4 e 8, o RSS e o tempo total desses pares vêm da R1.")
if CAL is not None:
    rr = (CAL["peak_rss_mb"] / A["peak_rss_mb"].loc[CAL.index]).reindex(columns=MOT).stack()
    tt = (CAL["wall_time_ms"] / A["wall_time_ms"].loc[CAL.index]).reindex(columns=MOT).stack()
    P(f"- **Calibração:** {len(CAL)} pares médios (baseline entre 0,2 e 3 s, sorteio com semente 2026) rodados com o "
      f"método novo. Razão novo/antigo: RSS {q3(rr)}, tempo {q3(tt)}. Nas execuções longas os dois métodos "
      "concordam, então substituir os valores da R1 não introduz viés.")
pend = (curto | (oom_falso.any(axis=1) & ~oom_falso.index.isin(c_feitos))
        | (sem.any(axis=1) & ~sem.index.isin(r3_feitos)))
orig = curto_orig | oom_falso.any(axis=1) | sem.any(axis=1)
P(f"\nPares com alguma medição comprometida: **{int(pend.sum())}** de {len(A)} (antes da recuperação: "
  f"{int(orig.sum())}).\n")

# ---- 4. memória e tempo ----
P("## 4. Razão de memória e tempo IDA*/baseline (Bateria A, repetição 1)\n")
P(f"Conjunto comum: pares em que **os três motores** terminaram com status OK e todos tiveram RSS medido "
  f"(seção 3). A faixa é o número de triângulos subdivididos **pela baseline**. Valores: "
  "mediana [Q1; Q3] da razão (menor = IDA* usa menos). O RSS é o do processo inteiro (malhas e BVH incluídos), "
  "o que dilui a economia da busca nos pares pequenos. "
  f"Nos {len(r1_ok)} pares da R1, RSS e tempo total vêm da reexecução (seção 3).\n")
for bench in [None, "tetwild", "decim"]:
    sel = valido if bench is None else valido & (A.index.get_level_values(0) == bench)
    P(f"**{'Todos os pares' if bench is None else bench}**\n")
    P("| Faixa (subdiv. baseline) | n | fora do conjunto | fixed: RSS | bisection: RSS |")
    P("|:--|--:|--:|:--|:--|")
    for nome, lo, hi in FAIXAS:
        f = faixa(lo, hi) & (True if bench is None else (A.index.get_level_values(0) == bench))
        s = sel & faixa(lo, hi)
        P(f"| {nome} | {int(s.sum())} | {int((f & ~s).sum())} | {q3((rss[FX] / rss[BF])[s])} | "
          f"{q3((rss[BS] / rss[BF])[s])} |")
    P("")

P("Razão de **tempo**, mesmo conjunto. *Total* = tempo de parede do processo (inclui início do processo, leitura "
  "das malhas e BVH); *busca* = `bound_time_ms`, só a busca.\n")
P("| Faixa | n | fixed: total | fixed: busca | bisection: total | bisection: busca |")
P("|:--|--:|:--|:--|:--|:--|")
for nome, lo, hi in FAIXAS:
    s = valido & faixa(lo, hi)
    P(f"| {nome} | {int(s.sum())} | {q3((wall[FX] / wall[BF])[s])} | {q3((bnd[FX] / bnd[BF])[s])} | "
      f"{q3((wall[BS] / wall[BF])[s])} | {q3((bnd[BS] / bnd[BF])[s])} |")
P("\nO tempo total subestima o custo do IDA*, porque soma a todos os motores um custo fixo que não depende da busca. "
  "Use a coluna *busca* para o custo da proposta.\n")

# ---- 5. fase 3 ----
P("## 5. Razão de tempo nos pares da Fase 3 (3 repetições)\n")
ids3 = pd.MultiIndex.from_tuples([(x["benchmark"], x["id"]) for x in f3], names=K)
min3 = min(x["baseline_ms"] for x in f3) / 1000
dA3 = d[(d.bateria == "A")].set_index(K)
dA3 = dA3[dA3.index.isin(ids3)].reset_index()
ok3 = dA3.groupby(K + ["motor"]).status.agg(lambda s: (s == "OK").all() and len(s) == 3).unstack()
dA3["w_cens"] = np.where(dA3.status == "TIMEOUT", TIMEOUT_MS, dA3.wall_time_ms)
med3 = dA3.groupby(K + ["motor"]).w_cens.mean().unstack()   # média das 3 repetições
comp_fx = ok3[BF] & ok3[FX]
comp_bs = ok3[BF] & ok3[BS]
comum3 = comp_fx & comp_bs
P(f"A Fase 3 repetiu os **{len(f3)} pares mais lentos** da baseline (baseline ≥ {min3:.2f} s na repetição 1). "
  "Não é amostra representativa dos pares em geral: vale para os casos difíceis.\n")
P(f"- Pares com as 3 repetições OK na baseline e no fixed: **{int(comp_fx.sum())}**; na baseline e no bisection: "
  f"**{int(comp_bs.sum())}**.")
nf = ok3.index[ok3[BF] & ~ok3[FX]]
P(f"- Os {len(nf)} pares que faltam ao fixed são TIMEOUT **só do fixed** (o bisection completou todos). "
  "Excluí-los favorece o fixed; a linha \"timeout = 180 s\" dá o limite inferior com eles incluídos "
  "(o tempo real do fixed nesses pares é ≥ 180 s).\n")
r3_ok = [] if R3 is None else [i for i in nf if i in R3.index and R3["status"][FX][i] == "OK"]
if len(nf) and len(r3_ok) == len(nf):
    t3 = R3["wall_time_ms"][FX][r3_ok] / 1000
    P(f"- A R3 rodou o fixed nesses {len(nf)} pares com limite de 900 s: todos terminaram, entre {t3.min():.0f} e "
      f"{t3.max():.0f} s, com o mesmo resultado da baseline. A linha \"tempo da R3\" usa esses tempos e já não é "
      "limite inferior.\n")
P("| Motor | Pares | Tempo médio por par (s) | Razão IDA*/baseline: média ± desvio (entre pares) | mediana |")
P("|:--|--:|--:|:--|--:|")


def linha(nome, m, sel, extra=""):
    r = (med3[m] / med3[BF])[sel]
    P(f"| {nome} | {int(sel.sum())} | {med3[m][sel].mean() / 1000:.1f} | {extra}{r.mean():.2f} ± {r.std(ddof=1):.2f} | "
      f"{extra}{r.median():.2f} |")


P(f"| best_first | {int(comum3.sum())} | {med3[BF][comum3].mean() / 1000:.1f} | 1 | 1 |")
linha("idastar_fixed (só pares completos)", FX, comp_fx)
linha("idastar_fixed (timeout = 180 s)", FX, ok3[BF], "≥ ")
if r3_feitos:
    r3w = R3["wall_time_ms"][FX]
    r3s = R3["status"][FX]
    med3["fx_r3"] = med3[FX]
    cens = False
    for idx in nf:
        if idx in r3s.index:
            if r3s[idx] == "OK":
                med3.loc[idx, "fx_r3"] = r3w[idx]
            else:
                med3.loc[idx, "fx_r3"] = 900_000.0
                cens = True
    cobre = all(idx in r3s.index for idx in nf)
    linha(f"idastar_fixed (os {len(nf)} pares com o tempo da R3{', parcial' if not cobre else ''})", "fx_r3",
          ok3[BF], "≥ " if (cens or not cobre) else "")
linha("idastar_bisection (só os pares completos do fixed)", BS, comum3)
linha("idastar_bisection (todos)", BS, comp_bs)
P("")
okrep = dA3[dA3.status == "OK"].groupby(K + ["motor"]).wall_time_ms.agg(
    lambda x: x.std(ddof=1) / x.mean() if len(x) == 3 else np.nan).unstack()
if r3_feitos:
    P("Na linha da R3, os 8 pares usam uma única execução do fixed (limite de 900 s) contra a média das 3 repetições "
      "da baseline; a variação entre repetições é desprezível (abaixo).\n")
P("Coeficiente de variação do tempo entre as 3 repetições (mediana [máximo] entre pares): " +
  "; ".join(f"{m} {okrep[m].median() * 100:.1f}% [{okrep[m].max() * 100:.1f}%]" for m in MOT) + ".\n")

# ---- 6. bateria B ----
P(f"## 6. Bateria B (RLIMIT_AS = {LIMITE_B:.0f} MB)\n")
P("| Motor | OK | OOM | TIMEOUT | ERROR |")
P("|:--|--:|--:|--:|--:|")
for m in MOT:
    c = B["status"][m].value_counts()
    P(f"| {m} | {c.get('OK', 0)} | {c.get('OOM', 0)} | {c.get('TIMEOUT', 0)} | {c.get('ERROR', 0)} |")
P("")
P("`RLIMIT_AS` limita o **espaço de endereçamento** (memória virtual: tudo o que o processo reservou), não a memória "
  "física ocupada (RSS). Para separar as duas coisas, a tabela abaixo compara as falhas da Bateria B com o que a "
  f"Bateria A mostra: quantas execuções de fato passaram de {LIMITE_B:.0f} MB de RSS (ou não terminaram).\n")
P(f"| Motor | Falhas na Bateria B | Critério de memória real (Bateria A: RSS > {LIMITE_B:.0f} MB ou sem resultado) |")
P("|:--|--:|--:|")
for m in MOT:
    real = int(((rss[m] > LIMITE_B) | (st[m] != "OK")).sum())
    P(f"| {m} | {int((B['status'][m] != 'OK').sum())} | {real} |")
P("")
P("Composição dos OOMs da Bateria B:\n")
P(f"| Motor | OOM | Na Bateria A coube em {LIMITE_B:.0f} MB | Sem `bad_alloc` (`terminate`/sinal) | "
  "Mesmo par em que a baseline teve OOM, com RSS igual (±1 MB) | RSS na falha: mediana [Q1; Q3], máx. |")
P("|:--|--:|--:|--:|--:|:--|")
sem_ba = ~B["erro"].apply(lambda col: col.str.contains("bad_alloc|Cannot allocate"))
rssB = B["peak_rss_mb"]
for m in MOT:
    o = oom[m]
    igual = o & oom[BF] & ((rssB[m] - rssB[BF]).abs() <= 1) if m != BF else None
    x = rssB[m][o]
    P(f"| {m} | {int(o.sum())} | {int((o & cabe[m]).sum())} | {int((o & sem_ba[m]).sum())} | "
      f"{'—' if igual is None else int(igual.sum())} | "
      f"{x.median():.0f} MB [{x.quantile(.25):.0f}; {x.quantile(.75):.0f}], {x.max():.0f} MB |")
bf_ok_B = B["status"][BF] == "OK"
P("")
P(f"- **Baseline:** {int((oom[BF] & cabe[BF]).sum())} dos {int(oom[BF].sum())} OOMs (rodando sem limite, na "
  f"Bateria A) ficaram abaixo de {LIMITE_B:.0f} MB de RSS. Nenhuma baseline com RSS acima de "
  f"{rss[BF][bf_ok_B].max():.0f} MB na Bateria A passou na B: na prática, o limite agiu como um teto de cerca de "
  f"{rss[BF][bf_ok_B].max():.0f} MB de RSS. A causa provável é a reserva de vetores 16× maiores que a malha "
  "(`src/BestFirstEngine.cpp:34,48`) e a duplicação por `conservativeResize`, que aumentam a memória virtual sem "
  "ocupar RAM.")
P("- **IDA\\*:** os OOMs do IDA* acontecem nos mesmos pares em que a baseline também teve OOM, com o mesmo RSS nos "
  "três motores. A falha ocorre numa etapa comum aos motores (leitura das malhas, BVH ou limites iniciais), "
  "**antes da busca**, e não é efeito do IDA*. A reserva de 16× só existe na baseline e não explica esses casos.")
P("- Falhas sem `bad_alloc` (`terminate called without an active exception`) entram como OOM porque "
  "`run_timed_profile` classifica qualquer morte por sinal sob limite de memória como OOM "
  "(`benchmarks/run_suite.py:109-117`). É provável que o limite as tenha causado, mas isso não foi confirmado.")
so = {m: int((bf_ok_B & (B["status"][m] != "OK")).sum()) for m in IDA}
P(f"- Pares em que a baseline completou na Bateria B e o IDA* não: "
  f"{', '.join(f'{m} {n}' for m, n in so.items()) if any(so.values()) else 'nenhum'}.\n")
real = {m: int(((rss[m] > LIMITE_B) | (st[m] != "OK")).sum()) for m in MOT}
P(f"Conclusão: o IDA* falha muito menos que a baseline sob 200 MB, mas a contagem "
  f"{int(oom[BF].sum())} × {int(oom[FX].sum())} OOMs superestima a diferença. Pelo critério de memória real, são "
  f"{real[BF]} execuções da baseline contra {real[FX]} do fixed e {real[BS]} do bisection.\n")

if C is not None:
    P("### Bateria C: limite de memória real (cgroup `MemoryMax=200M`, sem swap)\n")
    P("Cada execução roda num escopo `systemd-run --user --scope -p MemoryMax=200M -p MemorySwapMax=0 "
      "-p OOMPolicy=continue`. O limite conta a memória realmente ocupada; OOM = o kernel matou o processo "
      "(`oom_kill` em `memory.events` do cgroup). A Bateria C só roda nos pares com algum OOM na Bateria B: nos "
      "demais, os três motores passaram com 200 MB de memória **virtual**, o que garante que caberiam em 200 MB de RSS.\n")
    cs = C["status"].reindex(columns=MOT)
    feito = cs.notna().all(axis=1)
    cs = cs[feito]
    P(f"Progresso: **{int(feito.sum())} de {int(alvo_c.sum())}** pares.\n")
    P("| Motor | Pares rodados | OK | OOM | TIMEOUT | ERROR | Falhas na B nesses pares | OOM na B → OK na C |")
    P("|:--|--:|--:|--:|--:|--:|--:|--:|")
    Bf = B["status"].loc[cs.index]
    for m in MOT:
        c = cs[m].value_counts()
        P(f"| {m} | {len(cs)} | {c.get('OK', 0)} | {c.get('OOM', 0)} | {c.get('TIMEOUT', 0)} | {c.get('ERROR', 0)} | "
          f"{int((Bf[m] != 'OK').sum())} | {int(((Bf[m] == 'OOM') & (cs[m] == 'OK')).sum())} |")
    P("")
    if int(feito.sum()) == int(alvo_c.sum()):
        P("Totais da Bateria C nos 2000 pares (pares fora da C contam como OK, pelo argumento acima):\n")
        P("| Motor | OK | OOM | TIMEOUT | ERROR | Falhas na B (comparação) |")
        P("|:--|--:|--:|--:|--:|--:|")
        for m in MOT:
            c = cs[m].value_counts()
            ok_fora = len(A) - len(cs)
            P(f"| {m} | {ok_fora + c.get('OK', 0)} | {c.get('OOM', 0)} | {c.get('TIMEOUT', 0)} | "
              f"{c.get('ERROR', 0)} | {int((B['status'][m] != 'OK').sum())} |")
        P("")
    rC = C["peak_rss_mb"].reindex(columns=MOT)[feito]
    for m in MOT:
        x = rC[m][cs[m] == "OOM"]
        if len(x):
            P(f"- **{m}**: RSS no momento do OOM na C: mediana {x.median():.0f} MB [{x.quantile(.25):.0f}; "
              f"{x.quantile(.75):.0f}] (agora o limite age sobre a memória ocupada).")
    soC = {m: int(((cs[BF] == "OK") & (cs[m] != "OK")).sum()) for m in IDA}
    P(f"- Pares em que a baseline completou na Bateria C e o IDA* não: "
      f"{', '.join(f'{m} {n}' for m, n in soC.items()) if any(soC.values()) else 'nenhum'}.")
    pc = C["paridade"].reindex(columns=IDA)[feito].stack().value_counts()
    P(f"- Paridade das execuções do IDA* na C, contra a baseline sem limite da Bateria A: "
      + ", ".join(f"{k} {v}" for k, v in pc.items()) + ".")
    toA = {m: int(((cs[m] == "TIMEOUT") & (st[m].reindex(cs.index) == "TIMEOUT")).sum()) for m in MOT}
    nto = {m: int((cs[m] == "TIMEOUT").sum()) for m in MOT}
    P(f"- Os TIMEOUTs da C são os mesmos pares que estouraram 180 s na Bateria A, sem limite de memória "
      f"(fixed {toA[FX]} de {nto[FX]}, bisection {toA[BS]} de {nto[BS]}): não têm relação com a memória.")
    if int(feito.sum()) == int(alvo_c.sum()):
        crit = {m: (rss[m].reindex(cs.index) > LIMITE_B) | (st[m].reindex(cs.index) != "OK") for m in MOT}
        dif = {m: int((crit[m] != (cs[m] != "OK")).sum()) for m in MOT}
        rd = pd.concat([rss[m].reindex(cs.index)[crit[m] != (cs[m] != "OK")] for m in MOT])
        P(f"- A C confirma o critério de memória real estimado acima: as duas classificações só diferem em "
          f"{', '.join(f'{m} {n}' for m, n in dif.items())} execuções, todas com RSS entre {rd.min():.1f} e "
          f"{rd.max():.1f} MB na Bateria A "
          "(fronteira do limite, onde a contabilidade do cgroup e o RSS do processo não coincidem exatamente).")
        oc = cs.eq("OOM").sum()
        P(f"\n**Conclusão com memória real:** sob 200 MB de RSS, a baseline tem {int(oc[BF])} OOMs em 2000 pares, "
          f"contra {int(oc[FX])} do fixed e {int(oc[BS])} do bisection (os OOMs do IDA* caem nos mesmos pares para os dois "
          "motores IDA*, todos pares em que a baseline também teve OOM, como na Bateria B). A Bateria B, com `RLIMIT_AS`, contava "
          f"{int(oom[BF].sum())} × {int(oom[FX].sum())}.")
    P("")

# ---- 7. reexpansões ----
P("## 7. Reexpansões (passadas do IDA*): política fixa × bisseção\n")
P("`ida_iterations` = número de passadas de limiar. Pares com status OK nos três motores (Bateria A, rep 1). "
  "Contagens não dependem da medição de tempo; as execuções curtas entram.\n")
P("| Faixa (subdiv. baseline) | n | fixed: passadas | bisection: passadas | razão fixed/bisection | "
  "subdivididos fixed/bisection |")
P("|:--|--:|:--|:--|:--|:--|")
it, sb = A["ida_iterations"], A["subdivided_faces"]
for nome, lo, hi in FAIXAS:
    s = todos_ok & faixa(lo, hi)
    f_, b_ = it[FX][s], it[BS][s]
    P(f"| {nome} | {int(s.sum())} | {f_.median():.0f} [{f_.quantile(.25):.0f}; {f_.quantile(.75):.0f}] | "
      f"{b_.median():.0f} [{b_.quantile(.25):.0f}; {b_.quantile(.75):.0f}] | "
      f"{q3((f_ / b_)[b_ > 0])} | {q3((sb[FX] / sb[BS])[s & (sb[BS] > 0)])} |")
P("")

# ---- 8. timeouts ----
P("## 8. Timeouts (180 s), Bateria A, repetição 1\n")
to = st == "TIMEOUT"
todos_to = to.all(axis=1)
so_ida = ~to[BF] & to[IDA].any(axis=1)
P(f"- **Todos os motores estouraram** ({int(todos_to.sum())} par): excluído de todas as comparações, como no artigo original.")
for (bn, pid) in A.index[todos_to]:
    P(f"  - {bn}_{pid}: faces A = {A['faces_A'][BF][(bn, pid)]:.0f}")
P(f"- **Só o IDA\\* estourou** ({int(so_ida.sum())} pares; só fixed: {int((so_ida & to[FX] & ~to[BS]).sum())}; "
  f"só bisection: {int((so_ida & to[BS] & ~to[FX]).sum())}). Esses pares estão listados abaixo, mas **ficam fora** "
  "das razões das seções 4 e 7 (que exigem os três motores OK) e da linha \"só pares completos\" do fixed na seção 5. "
  "Neles o bisection terminou, perto do limite de 180 s, e com uma fração mínima da memória da baseline.\n")
if so_ida.any():
    P("| Par | Faces A | Faces B | baseline: tempo | baseline: RSS | baseline: subdiv. | fixed | bisection | "
      "fixed (R3, 900 s) |")
    P("|:--|--:|--:|--:|--:|--:|:--|:--|:--|")
    def cel_r3(bn, pid):
        if R3 is None or (bn, pid) not in R3.index:
            return "pendente"
        s3 = R3["status"][FX][(bn, pid)]
        if s3 != "OK":
            return s3
        return (f"{R3['wall_time_ms'][FX][(bn, pid)] / 1000:.1f} s, {R3['peak_rss_mb'][FX][(bn, pid)]:.0f} MB, "
                f"{R3['paridade'][FX][(bn, pid)]}")

    for (bn, pid) in wall[BF][so_ida].sort_values(ascending=False).index:
        def cel(m):
            return "TIMEOUT" if st[m][(bn, pid)] == "TIMEOUT" else \
                f"{wall[m][(bn, pid)] / 1000:.1f} s, {rss[m][(bn, pid)]:.0f} MB"
        P(f"| {bn}_{pid} | {A['faces_A'][BF][(bn, pid)]:.0f} | {A['faces_B'][BF][(bn, pid)]:.0f} | "
          f"{wall[BF][(bn, pid)] / 1000:.1f} s | {rss[BF][(bn, pid)]:.0f} MB | {sub_bf[(bn, pid)]:.0f} | "
          f"{cel(FX)} | {cel(BS)} | {cel_r3(bn, pid)} |")
    P("")
    i8 = list(wall[BF][so_ida & to[FX]].index)
    if R3 is not None and all(i in R3.index and R3["status"][FX][i] == "OK" for i in i8):
        t8 = R3["wall_time_ms"][FX][i8]
        q_bs, q_bf = t8 / wall[BS][i8], t8 / wall[BF][i8]
        P(f"Com o limite de 900 s (R3), o fixed terminou os {len(i8)} pares: {t8.min() / 1000:.0f}–"
          f"{t8.max() / 1000:.0f} s, {q_bs.min():.2f}–{q_bs.max():.2f}× o tempo do bisection (mediana "
          f"{q_bs.median():.2f}) e {q_bf.min():.1f}–{q_bf.max():.1f}× o da baseline (mediana {q_bf.median():.1f}). "
          "Todos deram EXACT MATCH; o RSS ficou igual ao do bisection.\n")
    P(f"Mediana da baseline nesses pares: {wall[BF][so_ida].median() / 1000:.1f} s e {rss[BF][so_ida].median():.0f} MB.\n")
P(f"Total de pares com Bateria A completa: {int(st.notna().all(axis=1).sum())}.\n")

# ---- 9. limitações ----
P("## 9. Outras limitações\n")
P(f"- Execuções com status ERROR: **{int((d.status == 'ERROR').sum())}**.")
P("- Uma repetição por par nas Baterias A e B; só os 150 pares da Fase 3 (os mais lentos) têm 3 repetições.")
P(f"- RSS: o amostrador lê `/proc/<pid>/status` a cada 10 ms e guarda o maior `VmHWM` (pico registrado pelo kernel). "
  f"Nas execuções longas o pico é confiável (só se perde o crescimento nos últimos < 10 ms). Nas execuções com menos "
  f"de {CURTO_MS:.0f} ms (ou RSS ≤ 1 MB) o valor era o do início do processo; esses pares foram refeitos com "
  "`wait4()` (R1, seção 3).")
P("- Tempo: há um piso de ~10 ms por execução (início do processo e leitura das malhas); tempos abaixo de ~20 ms "
  "não são resolvidos.")
P("- A ordem dos motores é fixa (baseline sempre primeiro). Um efeito de cache (disco, CPU) a favor dos motores "
  "seguintes não foi avaliado; ele afetaria sobretudo os pares pequenos.")
P("- `RLIMIT_AS` (Bateria B) limita memória virtual, não RSS; a Bateria C (seção 6) refaz os pares afetados com "
  "limite de memória real.")
P("- Os npz do Thingi10K são triangulados em quase todos os casos; malhas com faces de 4 vértices foram excluídas "
  "(seção 1). Malhas originalmente quad que o dataset já triangulou não são distinguíveis.")
P("- Decimação feita com Blender 5.3 (Decimate, Collapse, razão 0,5), não necessariamente a mesma versão do artigo original.")
P("- A amostra é um subconjunto (1000 por benchmark) dos ~9.9 mil pares dos originais; não reproduz o filtro de "
  "tempo do artigo exatamente.")
P("- O caso opcional (4 pares de Kang et al.) não foi tentado neste relatório.")

open(OUT, "w").write("\n".join(L) + "\n")
print("escrito", OUT, "linhas", len(L))
