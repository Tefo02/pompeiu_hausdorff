#!/usr/bin/env python3
"""Gera os dados das figuras e os números das tabelas do artigo a partir da
bateria Thingi10K.

Lê `resultados.csv` (Fases 1-3) e `recuperacao.csv` (etapas R1, R2 e R3 de
`recuperar.py`). Nos pares da R1, o pico de RSS da Bateria A vem da
reexecução medida com `wait4()`, como em `relatorio.py`.

Uso:
    python3 paper/scripts/dados_artigo.py [pasta_da_bateria]

A pasta padrão é `benchmarks/thingi10k` na raiz do repositório. Os arquivos
`.dat` são gravados em `paper/figuras/`; os números das tabelas vão para a
saída padrão.
"""
import csv
import os
import statistics as st
import sys
from collections import defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
DADOS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, "benchmarks", "thingi10k")
FIGURAS = os.path.join(AQUI, "..", "figuras")

if not os.path.exists(os.path.join(DADOS, "recuperacao.csv")):
    sys.exit(f"recuperacao.csv não encontrado em {DADOS}. Os dados vêm do branch "
             "bench/thingi10k (etapas R1-R3 de recuperar.py); passe a pasta da bateria "
             "como argumento ou faça o merge desse branch.")

BF, FX, BS = "best_first", "idastar_fixed", "idastar_bisection"
MOTORES = [BF, FX, BS]
BENCH = {"tetwild": "TetWild", "decim": "Decimação"}
FAIXAS = [(0, 1e3, "<1e3"), (1e3, 1e4, "1e3-1e4"), (1e4, 1e5, "1e4-1e5"), (1e5, float("inf"), ">1e5")]


def ler(nome):
    with open(os.path.join(DADOS, nome), newline="") as f:
        return list(csv.DictReader(f))


def q3(v):
    """Mediana [Q1; Q3], interpolação linear (igual a numpy.percentile)."""
    v = sorted(v)
    if not v:
        return "-"
    if len(v) == 1:
        return f"{v[0]:.3f} [{v[0]:.3f}; {v[0]:.3f}]"
    q = st.quantiles(v, n=4, method="inclusive")
    return f"{q[1]:.3f} [{q[0]:.3f}; {q[2]:.3f}]"


def faixa(subdiv):
    for lo, hi, nome in FAIXAS:
        if lo <= subdiv < hi:
            return nome
    raise ValueError(subdiv)


res = ler("resultados.csv")
rec = ler("recuperacao.csv")

# Bateria A, repetição 1, com o RSS da R1 nos pares refeitos.
A = {(x["benchmark"], x["par_id"], x["motor"]): x for x in res
     if x["bateria"] == "A" and x["repeticao"] == "1"}
R1 = {(x["benchmark"], x["par_id"], x["motor"]): x for x in rec if x["etapa"] == "R1"}
pares = sorted({(b, p) for b, p, _ in A})


def rss(b, p, m):
    fonte = R1 if (b, p, BF) in R1 and all(R1.get((b, p, k), {}).get("status") == "OK" for k in MOTORES) else A
    return float(fonte[(b, p, m)]["peak_rss_mb"])


def ok(b, p, motores=MOTORES):
    return all(A[(b, p, m)]["status"] == "OK" for m in motores)


def subdiv(b, p, m=BF):
    return int(A[(b, p, m)]["subdivided_faces"])


# ---------------------------------------------------------------------------
# Figura de dispersão: razão de RSS (bisection / baseline) x subdivisões.
# ---------------------------------------------------------------------------
os.makedirs(FIGURAS, exist_ok=True)
n_disp = 0
for b, arq in [("tetwild", "scatter_tetwild.dat"), ("decim", "scatter_decimacao.dat")]:
    linhas = []
    for bb, p in pares:
        if bb != b or not ok(b, p, [BF, BS]) or subdiv(b, p) < 1:
            continue
        linhas.append((subdiv(b, p), rss(b, p, BS) / rss(b, p, BF)))
    linhas.sort()
    n_disp += len(linhas)
    with open(os.path.join(FIGURAS, arq), "w") as f:
        f.write("subdiv ratio\n")
        for s, r in linhas:
            f.write(f"{s} {r:.6f}\n")
    acima = sum(r > 1.05 for _, r in linhas)
    print(f"[dispersão] {arq}: n={len(linhas)}, razão > 1,05: {acima}, "
          f"mín {min(r for _, r in linhas):.4f}, máx {max(r for _, r in linhas):.4f}")
print(f"[dispersão] total n={n_disp}")

# RSS absoluto (MiB) dos dois motores contra as subdivisões da baseline.
with open(os.path.join(FIGURAS, "rss_absoluto.dat"), "w") as f:
    f.write("subdiv base bis\n")
    for b, p in pares:
        if ok(b, p, [BF, BS]) and subdiv(b, p) >= 1:
            f.write(f"{subdiv(b, p)} {rss(b, p, BF):.2f} {rss(b, p, BS):.2f}\n")

# ---------------------------------------------------------------------------
# Tabela por subconjunto: razões de RSS e de tempo de busca.
# ---------------------------------------------------------------------------
print("\n[tabela por subconjunto] mediana [Q1; Q3] (pares com os 3 motores OK)")
grupos = defaultdict(lambda: defaultdict(list))
for b, p in pares:
    if not ok(b, p):
        continue
    k = (b, faixa(subdiv(b, p)))
    bt0 = float(A[(b, p, BF)]["bound_time_ms"])
    for m in (FX, BS):
        grupos[k][m + "_rss"].append(rss(b, p, m) / rss(b, p, BF))
        if bt0 > 0:
            grupos[k][m + "_busca"].append(float(A[(b, p, m)]["bound_time_ms"]) / bt0)
for b in BENCH:
    for _, _, nome in FAIXAS:
        g = grupos[(b, nome)]
        print(f"  {BENCH[b]:9s} {nome:8s} n={len(g[FX + '_rss']):3d} | fixed RSS {q3(g[FX + '_rss'])} "
              f"busca {q3(g[FX + '_busca'])} | bisection RSS {q3(g[BS + '_rss'])} busca {q3(g[BS + '_busca'])}")

# ---------------------------------------------------------------------------
# Reexpansões: passadas e triângulos subdivididos IDA*/baseline.
# ---------------------------------------------------------------------------
print("\n[reexpansões] pares com os 3 motores OK e >= 1 subdivisão na baseline")
for _, _, nome in FAIXAS:
    pf, pb, rf, rb = [], [], [], []
    for b, p in pares:
        if not ok(b, p) or subdiv(b, p) < 1 or faixa(subdiv(b, p)) != nome:
            continue
        pf.append(int(A[(b, p, FX)]["ida_iterations"]))
        pb.append(int(A[(b, p, BS)]["ida_iterations"]))
        rf.append(subdiv(b, p, FX) / subdiv(b, p))
        rb.append(subdiv(b, p, BS) / subdiv(b, p))
    print(f"  {nome:8s} n={len(pf):3d} | passadas fixed {q3(pf)} bisection {q3(pb)} | "
          f"subdiv IDA*/base fixed {q3(rf)} bisection {q3(rb)}")

# ---------------------------------------------------------------------------
# Memória da baseline por subdivisão e parte fixa por subconjunto.
# ---------------------------------------------------------------------------
print("\n[memória] faixa > 1e5")
bps = [(rss(b, p, BF) - rss(b, p, BS)) * 2**20 / subdiv(b, p)
       for b, p in pares if ok(b, p) and subdiv(b, p) >= 1e5]
print(f"  bytes extras da baseline por subdivisão: {q3(bps)} (n={len(bps)})")
for lo, hi in [(1e5, 3e5), (3e5, 1e6), (1e6, float("inf"))]:
    for b in BENCH:
        sel = [p for bb, p in pares if bb == b and ok(b, p) and lo <= subdiv(b, p) < hi]
        if not sel:
            continue
        fixo = [rss(b, p, BS) for p in sel]
        faces = [int(A[(b, p, BF)]["faces_A"]) + int(A[(b, p, BF)]["faces_B"]) for p in sel]
        razao = [rss(b, p, BS) / rss(b, p, BF) for p in sel]
        sub_face = [subdiv(b, p) / int(A[(b, p, BF)]["faces_A"]) for p in sel]
        bpsb = [(rss(b, p, BF) - rss(b, p, BS)) * 2**20 / subdiv(b, p) for p in sel]
        print(f"  [{lo:.0e}, {hi:.0e}) {BENCH[b]:9s} n={len(sel):3d} | RSS IDA* {st.median(fixo):6.1f} MiB | "
              f"faces A+B {int(st.median(faces)):7d} | subdiv/face A {st.median(sub_face):7.1f} | "
              f"B/subdiv {st.median(bpsb):4.0f} | razão RSS {st.median(razao):.3f}")

# ---------------------------------------------------------------------------
# OOMs do IDA* na Bateria C: instante da falha x início da busca na Bateria A.
# ---------------------------------------------------------------------------
print("\n[OOM na Bateria C] tempo até o OOM x pré-processamento na Bateria A (bisection)")
oom = defaultdict(list)
for x in rec:
    if x["etapa"] == "R2" and x["status"] == "OOM" and x["motor"] != BF:
        oom[(x["benchmark"], x["par_id"])].append(float(x["wall_time_ms"]))
for (b, p), tempos in sorted(oom.items()):
    a = A[(b, p, BS)]
    pre = float(a["wall_time_ms"]) - float(a["bound_time_ms"])
    quando = "antes da busca" if max(tempos) < pre else "DURANTE a busca"
    print(f"  {b}_{p}: OOM em {min(tempos) / 1000:.2f}-{max(tempos) / 1000:.2f} s; busca começa em "
          f"{pre / 1000:.2f} s na A; RSS do IDA* sem limite {float(a['peak_rss_mb']):.1f} MiB -> {quando}")

# ---------------------------------------------------------------------------
# Tempo de busca: razão IDA*/baseline por par e custo por subdivisão.
# ---------------------------------------------------------------------------
print("\n[tempo] custo da busca por subdivisão (µs), pares com os 3 motores OK")
with open(os.path.join(FIGURAS, "tempo_busca.dat"), "w") as f:
    f.write("subdiv fixed bis\n")
    for b, p in pares:
        if not ok(b, p) or subdiv(b, p) < 1:
            continue
        bt0 = float(A[(b, p, BF)]["bound_time_ms"])
        if bt0 <= 0:
            continue
        f.write(f"{subdiv(b, p)} {float(A[(b, p, FX)]['bound_time_ms']) / bt0:.4f} "
                f"{float(A[(b, p, BS)]['bound_time_ms']) / bt0:.4f}\n")
for _, _, nome in FAIXAS[1:]:
    us = defaultdict(list)
    for b, p in pares:
        if not ok(b, p) or subdiv(b, p) < 1 or faixa(subdiv(b, p)) != nome:
            continue
        for m in MOTORES:
            us[m].append(1000 * float(A[(b, p, m)]["bound_time_ms"]) / subdiv(b, p, m))
    print(f"  {nome:8s} n={len(us[BF]):3d} | " +
          " | ".join(f"{m} {q3(us[m])}" for m in MOTORES))
