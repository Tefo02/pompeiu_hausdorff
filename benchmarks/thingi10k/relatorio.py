#!/usr/bin/env python3
"""Gera RELATORIO.md a partir de resultados.csv, exclusoes.csv e manifestos."""
import csv
import collections
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, sys.argv[1] if len(sys.argv) > 1 else "RELATORIO.md")
MOT = ["best_first", "idastar_fixed", "idastar_bisection"]
IDA = MOT[1:]
FAIXAS = [("<1e3", 0, 1e3), ("1e3–1e4", 1e3, 1e4), ("1e4–1e5", 1e4, 1e5), (">1e5", 1e5, float("inf"))]


def rd(name):
    p = os.path.join(HERE, name)
    return list(csv.DictReader(open(p))) if os.path.exists(p) else []


rows = rd("resultados.csv")
exc = rd("exclusoes.csv")
man = json.load(open(os.path.join(HERE, "manifesto.json")))
m2 = json.load(open(os.path.join(HERE, "manifesto_fase2.json")))

for r in rows:
    for k in ["peak_rss_mb", "wall_time_ms", "subdivided_faces", "ida_iterations", "faces_A", "faces_B"]:
        try:
            r[k] = float(r[k])
        except (ValueError, TypeError):
            r[k] = float("nan")

# índice: (bench, par, bateria, rep) -> {motor: row}
idx = collections.defaultdict(dict)
for r in rows:
    idx[(r["benchmark"], r["par_id"], r["bateria"], r["repeticao"])][r["motor"]] = r


def q3(xs):
    xs = np.asarray(xs, float)
    if len(xs) == 0:
        return "—"
    a, b, c = np.percentile(xs, [25, 50, 75])
    return f"{b:.3f} [{a:.3f}; {c:.3f}]"


def fmt_ms(x):
    return f"{x/1000:.1f} s"


L = []
P = L.append
P("# Relatório da bateria Thingi10K (TetWild e Decimação)\n")
P("Comparação do motor best-first (baseline) com o IDA* (`idastar_fixed` e `idastar_bisection`).")
P("ε = 1e-4, `max_factor` = 1e6, `normalize` = 1, tempo máximo de 180 s por execução. "
  "Detalhes do ambiente em `AMBIENTE.md`. Dados brutos em `resultados.csv`.\n")

# ---- 1. amostra ----
P("## 1. Amostra, exclusões e limitações de seleção\n")
P("| Benchmark | Pool válido | Pares na amostra | Com as 6 execuções (A+B) | Piloto |")
P("|:--|--:|--:|--:|--:|")
for b in ["tetwild", "decim"]:
    pares = {pid for (bn, pid, bat, rep) in idx if bn == b and bat == "B" and rep == "1"}
    pil = sum(1 for c in man["benchmarks"][b]["candidatos"] if c.get("piloto"))
    P(f"| {b} | {man['benchmarks'][b]['pool']} | {len(m2['selecao'][b])} | {len(pares)} | {pil} |")
P("\nAmostra estratificada por quartil de faces de A (semente 2026), com o dobro de peso no quartil superior "
  f"(N = {m2['N']} por benchmark). Os pares do piloto fazem parte da amostra.\n")
c = collections.Counter((e["benchmark"], e["etapa"], e["motivo"].split("(")[0].strip()) for e in exc)
P("**Exclusões:**\n")
P("| Benchmark | Etapa | Motivo | Qtde |")
P("|:--|:--|:--|--:|")
for (b, et, mo), n in sorted(c.items()):
    P(f"| {b} | {et} | {mo} | {n} |")
P("\nCandidatos excluídos foram substituídos pelo próximo sorteado do mesmo quartil, "
  "exceto falhas de decimação durante a execução (não há reposição).\n")

# ---- 2. paridade ----
P("## 2. Paridade em relação à baseline\n")
P("Critério de `check_parity` (run_suite.py): *EXACT MATCH* = limites idênticos (<1e-8); *CONVERGED* = "
  "intervalos sobrepostos e gap ≤ ε·dA; *DIVERGENCE* = caso contrário (indicaria erro do IDA*).\n")
P("| Bateria | Motor | EXACT MATCH | CONVERGED | **DIVERGENCE** | Sem base (baseline falhou) | TIMEOUT/OOM/ERROR |")
P("|:--|:--|--:|--:|--:|--:|--:|")
div_total = 0
for bat in ["A", "B"]:
    for m in IDA:
        cnt = collections.Counter(r["paridade"] for r in rows
                                  if r["motor"] == m and r["bateria"] == bat and r["repeticao"] == "1")
        fal = cnt["TIMEOUT"] + cnt["OOM"] + cnt["ERROR"]
        div_total += cnt["DIVERGENCE"]
        P(f"| {bat} | {m} | {cnt['EXACT MATCH']} | {cnt['CONVERGED']} | **{cnt['DIVERGENCE']}** | "
          f"{cnt['OK (No Base)']} | {fal} |")
P("")
if div_total:
    P("> ⚠️ **HÁ DIVERGÊNCIAS.** Pares:\n")
    for r in rows:
        if r["paridade"] == "DIVERGENCE":
            P(f"> - {r['benchmark']}_{r['par_id']} bateria {r['bateria']} rep {r['repeticao']} {r['motor']}")
    P("")
else:
    P("**Nenhuma divergência** em nenhuma bateria ou repetição.\n")

# ---- 3. memória ----
P("## 3. Razão de memória IDA*/baseline (Bateria A, repetição 1)\n")
P("Pares em que a baseline e o motor IDA* terminaram com status OK. A faixa é o número de triângulos "
  "subdivididos **pela baseline**. Valores: mediana [Q1; Q3] da razão do pico de RSS (menor = IDA* usa menos memória).\n")


def razoes(motor, campo, bench=None):
    out = collections.defaultdict(list)
    for (bn, pid, bat, rep), d in idx.items():
        if bat != "A" or rep != "1" or (bench and bn != bench):
            continue
        b, i = d.get("best_first"), d.get(motor)
        if not b or not i or b["status"] != "OK" or i["status"] != "OK":
            continue
        for nome, lo, hi in FAIXAS:
            if lo <= b["subdivided_faces"] < hi:
                if b[campo] > 0:
                    out[nome].append(i[campo] / b[campo])
    return out


for bench in [None, "tetwild", "decim"]:
    P(f"**{'Todos os pares' if not bench else bench}**\n")
    P("| Faixa (subdiv. baseline) | n | fixed: RSS | bisection: RSS |")
    P("|:--|--:|:--|:--|")
    rf, rb = razoes("idastar_fixed", "peak_rss_mb", bench), razoes("idastar_bisection", "peak_rss_mb", bench)
    for nome, _, _ in FAIXAS:
        P(f"| {nome} | {len(rf[nome])} | {q3(rf[nome])} | {q3(rb[nome])} |")
    P("")

P("Razão de **tempo** IDA*/baseline na repetição 1 da Bateria A, pelas mesmas faixas:\n")
P("| Faixa | n | fixed: tempo | bisection: tempo |")
P("|:--|--:|:--|:--|")
tf, tb = razoes("idastar_fixed", "wall_time_ms"), razoes("idastar_bisection", "wall_time_ms")
for nome, _, _ in FAIXAS:
    P(f"| {nome} | {len(tf[nome])} | {q3(tf[nome])} | {q3(tb[nome])} |")
P("")

# ---- 4. fase 3 ----
P("## 4. Razão de tempo nos pares da Fase 3 (3 repetições)\n")
ratios = {m: [] for m in IDA}
tempos = {m: [] for m in MOT}
n3 = 0
for (bn, pid, bat, rep), d in list(idx.items()):
    if bat != "A" or rep != "1":
        continue
    reps = [idx.get((bn, pid, "A", str(k))) for k in (1, 2, 3)]
    if not all(reps) or not all(len(x) == 3 and all(v["status"] == "OK" for v in x.values()) for x in reps):
        continue
    n3 += 1
    med = {m: np.mean([x[m]["wall_time_ms"] for x in reps]) for m in MOT}
    for m in MOT:
        tempos[m].append(med[m])
    for m in IDA:
        ratios[m].append(med[m] / med["best_first"])
P(f"Pares com 3 repetições completas e status OK nos 3 motores: **{n3}** de 150 escolhidos. "
  "Os demais tiveram TIMEOUT em algum motor (180 s) e ficam **fora** desta média; como quem estoura é quase "
  "sempre o IDA*, a razão de tempo aqui é **subestimada** (viés a favor do IDA*). Ver seção 7.\n")
if n3:
    P("| Motor | Tempo médio por par (s) | Razão IDA*/baseline: média ± desvio (entre pares) | mediana |")
    P("|:--|--:|:--|--:|")
    P(f"| best_first | {np.mean(tempos['best_first'])/1000:.1f} | 1 | 1 |")
    for m in IDA:
        r = np.array(ratios[m])
        P(f"| {m} | {np.mean(tempos[m])/1000:.1f} | {r.mean():.2f} ± {r.std(ddof=1) if len(r)>1 else 0:.2f} | {np.median(r):.2f} |")
    P("")
    # variabilidade intra-par
    cv = {m: [] for m in MOT}
    for (bn, pid, bat, rep), d in idx.items():
        if bat != "A" or rep != "1":
            continue
        reps = [idx.get((bn, pid, "A", str(k))) for k in (1, 2, 3)]
        if not all(reps) or not all(x.get(m, {}).get("status") == "OK" for x in reps for m in MOT):
            continue
        for m in MOT:
            t = [x[m]["wall_time_ms"] for x in reps]
            cv[m].append(np.std(t, ddof=1) / np.mean(t))
    P("Coeficiente de variação do tempo entre as 3 repetições (mediana entre pares): " +
      "; ".join(f"{m} {np.median(v)*100:.1f}%" for m, v in cv.items() if v) + ".\n")

# ---- 5. bateria B ----
P("## 5. Bateria B (RLIMIT_AS = 200 MB)\n")
P("| Motor | OK | OOM | TIMEOUT | ERROR |")
P("|:--|--:|--:|--:|--:|")
for m in MOT:
    cnt = collections.Counter(r["status"] for r in rows if r["motor"] == m and r["bateria"] == "B")
    P(f"| {m} | {cnt['OK']} | {cnt['OOM']} | {cnt['TIMEOUT']} | {cnt['ERROR']} |")
P("")
for m in MOT:
    oo = [r["peak_rss_mb"] for r in rows if r["motor"] == m and r["bateria"] == "B" and r["status"] == "OOM"]
    if oo:
        P(f"- **{m}**: {len(oo)} OOM; RSS no momento da falha: mediana {np.median(oo):.0f} MB "
          f"[{np.percentile(oo,25):.0f}; {np.percentile(oo,75):.0f}], máximo {max(oo):.0f} MB; "
          f"{sum(1 for x in oo if x < 140)} abaixo de 140 MB (70% do limite).")
P("\nRSS bem abaixo de 200 MB no momento do OOM indica que o **espaço de endereçamento** (`RLIMIT_AS`) se "
  "esgotou pela pré-alocação de 16× e pela duplicação dos vetores, e não por memória realmente ocupada. "
  "O limite mede memória virtual, não RSS.\n")
# baseline passou em B mas IDA* não?
so_ida = collections.Counter()
for (bn, pid, bat, rep), d in idx.items():
    if bat == "B" and rep == "1" and d.get("best_first", {}).get("status") == "OK":
        for m in IDA:
            if d.get(m, {}).get("status") != "OK":
                so_ida[m] += 1
P(f"Pares em que a baseline completou na Bateria B e o IDA* não: {dict(so_ida) or 'nenhum'}.\n")

# ---- 6. reexpansões ----
P("## 6. Reexpansões (passadas do IDA*): política fixa × bisseção\n")
P("`ida_iterations` = número de passadas de limiar. Pares com status OK nos dois motores (Bateria A, rep 1).\n")
P("| Faixa (subdiv. baseline) | n | fixed: passadas | bisection: passadas | razão fixed/bisection | "
  "subdivididos fixed/bisection |")
P("|:--|--:|:--|:--|:--|:--|")
for nome, lo, hi in FAIXAS:
    f_, b_, ra, rs = [], [], [], []
    for (bn, pid, bat, rep), d in idx.items():
        if bat != "A" or rep != "1":
            continue
        bf, f, b = d.get("best_first"), d.get("idastar_fixed"), d.get("idastar_bisection")
        if not (bf and f and b) or bf["status"] != "OK" or f["status"] != "OK" or b["status"] != "OK":
            continue
        if lo <= bf["subdivided_faces"] < hi:
            f_.append(f["ida_iterations"])
            b_.append(b["ida_iterations"])
            if b["ida_iterations"] > 0:
                ra.append(f["ida_iterations"] / b["ida_iterations"])
            if b["subdivided_faces"] > 0:
                rs.append(f["subdivided_faces"] / b["subdivided_faces"])
    if f_:
        P(f"| {nome} | {len(f_)} | {np.median(f_):.0f} [{np.percentile(f_,25):.0f}; {np.percentile(f_,75):.0f}] | "
          f"{np.median(b_):.0f} [{np.percentile(b_,25):.0f}; {np.percentile(b_,75):.0f}] | "
          f"{q3(ra)} | {q3(rs)} |")
P("")

# ---- 7. timeouts ----
P("## 7. Timeouts (180 s), Bateria A, repetição 1\n")
todos, so_ida_p, so_fixed, so_bis = [], [], [], []
for (bn, pid, bat, rep), d in idx.items():
    if bat != "A" or rep != "1" or len(d) < 3:
        continue
    to = {m for m in MOT if d[m]["status"] == "TIMEOUT"}
    if to == set(MOT):
        todos.append((bn, pid, d))
    elif "best_first" not in to and to:
        so_ida_p.append((bn, pid, d))
        if to == {"idastar_fixed"}:
            so_fixed.append(pid)
        elif to == {"idastar_bisection"}:
            so_bis.append(pid)
P(f"- **Todos os motores estouraram** ({len(todos)} pares): excluídos da comparação, como no artigo original.")
for bn, pid, d in todos:
    P(f"  - {bn}_{pid}: faces A = {d['best_first']['faces_A']:.0f}")
P(f"- **Só o IDA* estourou** ({len(so_ida_p)} pares; só fixed: {len(so_fixed)}; só bisection: {len(so_bis)}). "
  "Esses pares **não foram descartados**: mostram o custo de tempo da proposta.\n")
if so_ida_p:
    P("| Par | Faces A | Faces B | baseline: tempo | baseline: RSS | baseline: subdiv. | fixed | bisection |")
    P("|:--|--:|--:|--:|--:|--:|:--|:--|")
    for bn, pid, d in sorted(so_ida_p, key=lambda x: -x[2]["best_first"]["wall_time_ms"]):
        b = d["best_first"]

        def cel(m):
            r = d[m]
            return "TIMEOUT" if r["status"] == "TIMEOUT" else f"{fmt_ms(r['wall_time_ms'])}, {r['peak_rss_mb']:.0f} MB"
        P(f"| {bn}_{pid} | {b['faces_A']:.0f} | {b['faces_B']:.0f} | {fmt_ms(b['wall_time_ms'])} | "
          f"{b['peak_rss_mb']:.0f} MB | {b['subdivided_faces']:.0f} | {cel('idastar_fixed')} | {cel('idastar_bisection')} |")
    P("")
    P(f"Mediana da baseline nesses pares: {np.median([d['best_first']['wall_time_ms'] for _,_,d in so_ida_p])/1000:.1f} s "
      f"e {np.median([d['best_first']['peak_rss_mb'] for _,_,d in so_ida_p]):.0f} MB.\n")
tot_A = sum(1 for (bn, pid, bat, rep), d in idx.items() if bat == "A" and rep == "1" and len(d) == 3)
P(f"Total de pares com Bateria A completa: {tot_A}.\n")

# ---- 8. limitações ----
P("## 8. Outras limitações\n")
errs = [r for r in rows if r["status"] == "ERROR"]
P(f"- Execuções com status ERROR: **{len(errs)}**" + (" (ver `resultados.csv`, coluna `erro`)." if errs else "."))
P("- Uma repetição por par nas Baterias A e B; só os pares da Fase 3 têm 3 repetições (e foram escolhidos "
  "entre os mais lentos, o que não é amostra representativa para a razão de tempo geral).")
P("- A Fase 3 usa apenas pares em que a baseline levou ≥ 1 s; a razão de tempo dela **não** vale para os pares pequenos.")
P("- Os npz do Thingi10K já são triangulados; quads só são detectáveis quando o npz expõe faces de 4 vértices "
  "(foram excluídos). Malhas originalmente quad que o dataset triangulou não são distinguíveis.")
P("- Decimação feita com Blender 5.3 (Decimate, Collapse, razão 0,5), não necessariamente a mesma versão do artigo original.")
P("- A amostra é um subconjunto (1000 por benchmark) dos ~9.9 mil pares dos originais; não reproduz o filtro de "
  "tempo do artigo exatamente.")
P("- Pico de RSS amostrado a cada 10 ms (`/proc/<pid>/status`): picos mais curtos podem ser subestimados.")
P("- `RLIMIT_AS` limita memória virtual; ver seção 5.")
P("- O caso opcional (4 pares de Kang et al.) não foi tentado neste relatório.")

open(OUT, "w").write("\n".join(L) + "\n")
print("escrito", OUT, "linhas", len(L))
