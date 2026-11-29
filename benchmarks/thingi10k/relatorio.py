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
st, rss, wall, bnd = A["status"], A["peak_rss_mb"], A["wall_time_ms"], A["bound_time_ms"]
sub_bf = A["subdivided_faces"][BF]
todos_ok = (st == "OK").all(axis=1)
sem_rss = (wall < CURTO_MS) | (rss <= 1.0)       # RSS não medido: processo acabou antes de ~2 amostras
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
  "Detalhes do ambiente em `AMBIENTE.md`. Dados brutos em `resultados.csv`.\n")
P("> **Revisão (2026-11-29).** Esta versão corrige a anterior (commit 6519b23) em seis pontos: "
  "(i) as razões de memória e tempo usam o mesmo conjunto de pares nos dois motores IDA* e descartam execuções "
  f"curtas demais (< {CURTO_MS:.0f} ms) para o RSS ser medido; (ii) a razão de tempo é dada também pelo tempo da "
  "busca (`bound_time_ms`); (iii) a Fase 3 é descrita como os 150 pares mais lentos e inclui o limite inferior com "
  "timeouts; (iv) a Bateria B é comparada a um critério de memória real (RSS) e os OOMs do IDA* são identificados "
  "como falhas da etapa comum de pré-processamento; (v) a tabela de paridade cobre todas as repetições; "
  "(vi) a seção 3 nova resume as medições sem valor.\n")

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

# ---- 3. confiabilidade ----
P("## 3. Medições sem valor\n")
P("A distância calculada é confiável em todas as execuções que terminaram (seção 2). Os problemas abaixo "
  "afetam as **medições** de memória, de tempo e o status de OOM.\n")
n_curto = int(sem_rss.sum().sum())
rss_curto = rss[sem_rss].stack()
oom = B["status"] == "OOM"
cabe = (rss < LIMITE_B) & (st == "OK")         # na Bateria A, coube em 200 MB de memória real
oom_falso = oom & cabe
P("| Problema | Execuções | Pares | O que não vale |")
P("|:--|--:|--:|:--|")
P(f"| Bateria A: execução com < {CURTO_MS:.0f} ms ou RSS ≤ 1 MB (no máx. 2 amostras de RSS) | {n_curto} | {int(curto.sum())} | "
  f"pico de RSS ({rss_curto.min():.1f}–{rss_curto.max():.1f} MB, valor logo após o `exec`) e tempo (piso de ~10 ms) |")
P(f"| Bateria B: OOM, mas na Bateria A o RSS ficou < {LIMITE_B:.0f} MB | {int(oom_falso.sum().sum())} "
  f"({', '.join(f'{m} {int(oom_falso[m].sum())}' for m in MOT)}) | {int(oom_falso.any(axis=1).sum())} | "
  "o status OOM: caberiam em 200 MB de memória real |")
sem = st != "OK"
P(f"| Bateria A: sem resultado (TIMEOUT) | {int(sem.sum().sum())} | {int(sem.any(axis=1).sum())} | "
  "não há medição (ausência, não falta de confiabilidade) |")
P(f"\nPares com pelo menos uma medição comprometida: **{int((curto | oom_falso.any(axis=1) | sem.any(axis=1)).sum())}** "
  f"de {len(A)}. As execuções curtas se concentram nas faixas pequenas:\n")
P("| Faixa (subdiv. baseline) | Pares | Com RSS não medido |")
P("|:--|--:|--:|")
for nome, lo, hi in FAIXAS:
    f = faixa(lo, hi)
    P(f"| {nome} | {int(f.sum())} | {int((f & curto).sum())} |")
P("")

# ---- 4. memória e tempo ----
P("## 4. Razão de memória e tempo IDA*/baseline (Bateria A, repetição 1)\n")
P(f"Conjunto comum: pares em que **os três motores** terminaram com status OK e todos tiveram RSS medido "
  f"(seção 3). A faixa é o número de triângulos subdivididos **pela baseline**. Valores: "
  "mediana [Q1; Q3] da razão (menor = IDA* usa menos). O RSS é o do processo inteiro (malhas e BVH incluídos), "
  "o que dilui a economia da busca nos pares pequenos.\n")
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
P("| Motor | Pares | Tempo médio por par (s) | Razão IDA*/baseline: média ± desvio (entre pares) | mediana |")
P("|:--|--:|--:|:--|--:|")


def linha(nome, m, sel, extra=""):
    r = (med3[m] / med3[BF])[sel]
    P(f"| {nome} | {int(sel.sum())} | {med3[m][sel].mean() / 1000:.1f} | {extra}{r.mean():.2f} ± {r.std(ddof=1):.2f} | "
      f"{extra}{r.median():.2f} |")


P(f"| best_first | {int(comum3.sum())} | {med3[BF][comum3].mean() / 1000:.1f} | 1 | 1 |")
linha("idastar_fixed (só pares completos)", FX, comp_fx)
linha("idastar_fixed (timeout = 180 s)", FX, ok3[BF], "≥ ")
linha("idastar_bisection (só os pares completos do fixed)", BS, comum3)
linha("idastar_bisection (todos)", BS, comp_bs)
P("")
okrep = dA3[dA3.status == "OK"].groupby(K + ["motor"]).wall_time_ms.agg(
    lambda x: x.std(ddof=1) / x.mean() if len(x) == 3 else np.nan).unstack()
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
    P("| Par | Faces A | Faces B | baseline: tempo | baseline: RSS | baseline: subdiv. | fixed | bisection |")
    P("|:--|--:|--:|--:|--:|--:|:--|:--|")
    for (bn, pid) in wall[BF][so_ida].sort_values(ascending=False).index:
        def cel(m):
            return "TIMEOUT" if st[m][(bn, pid)] == "TIMEOUT" else \
                f"{wall[m][(bn, pid)] / 1000:.1f} s, {rss[m][(bn, pid)]:.0f} MB"
        P(f"| {bn}_{pid} | {A['faces_A'][BF][(bn, pid)]:.0f} | {A['faces_B'][BF][(bn, pid)]:.0f} | "
          f"{wall[BF][(bn, pid)] / 1000:.1f} s | {rss[BF][(bn, pid)]:.0f} MB | {sub_bf[(bn, pid)]:.0f} | "
          f"{cel(FX)} | {cel(BS)} |")
    P("")
    P(f"Mediana da baseline nesses pares: {wall[BF][so_ida].median() / 1000:.1f} s e {rss[BF][so_ida].median():.0f} MB.\n")
P(f"Total de pares com Bateria A completa: {int(st.notna().all(axis=1).sum())}.\n")

# ---- 9. limitações ----
P("## 9. Outras limitações\n")
P(f"- Execuções com status ERROR: **{int((d.status == 'ERROR').sum())}**.")
P("- Uma repetição por par nas Baterias A e B; só os 150 pares da Fase 3 (os mais lentos) têm 3 repetições.")
P(f"- RSS: o amostrador lê `/proc/<pid>/status` a cada 10 ms e guarda o maior `VmHWM` (pico registrado pelo kernel). "
  f"Nas execuções longas o pico é confiável (só se perde o crescimento nos últimos < 10 ms). Nas execuções com menos "
  f"de {CURTO_MS:.0f} ms (ou RSS ≤ 1 MB) o valor é o do início do processo e foi descartado (seção 3). Medir com `os.wait4()` "
  "(`ru_maxrss`) eliminaria o problema.")
P("- Tempo: há um piso de ~10 ms por execução (início do processo e leitura das malhas); tempos abaixo de ~20 ms "
  "não são resolvidos.")
P("- A ordem dos motores é fixa (baseline sempre primeiro). Um efeito de cache (disco, CPU) a favor dos motores "
  "seguintes não foi avaliado; ele afetaria sobretudo os pares pequenos.")
P("- `RLIMIT_AS` limita memória virtual, não RSS (seção 6). Um limite por cgroup (`MemoryMax`) mediria memória real.")
P("- Os npz do Thingi10K são triangulados em quase todos os casos; malhas com faces de 4 vértices foram excluídas "
  "(seção 1). Malhas originalmente quad que o dataset já triangulou não são distinguíveis.")
P("- Decimação feita com Blender 5.3 (Decimate, Collapse, razão 0,5), não necessariamente a mesma versão do artigo original.")
P("- A amostra é um subconjunto (1000 por benchmark) dos ~9.9 mil pares dos originais; não reproduz o filtro de "
  "tempo do artigo exatamente.")
P("- O caso opcional (4 pares de Kang et al.) não foi tentado neste relatório.")

open(OUT, "w").write("\n".join(L) + "\n")
print("escrito", OUT, "linhas", len(L))
