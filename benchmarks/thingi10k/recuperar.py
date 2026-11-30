#!/usr/bin/env python3
"""
recuperar.py - Refaz só as medições com problema da bateria Thingi10K.

Não altera resultados.csv. Grava em recuperacao.csv (append, retomável).

Etapas:
  R1     Bateria A, 3 motores, nos pares em que algum motor teve RSS não medido
         (execução < 20 ms ou RSS <= 1 MB com o amostrador de 10 ms).
  calib  Bateria A, 3 motores, em 30 pares médios sorteados: compara o método novo
         de RSS com o amostrador antigo.
  R2     Bateria C (memória real): cgroup MemoryMax=200M, sem swap, 3 motores, nos
         pares com algum OOM na Bateria B (RLIMIT_AS). Pares que passaram na B não
         precisam rodar: caber em 200 MB de memória virtual implica caber em 200 MB de RSS.
  R3     idastar_fixed com limite de 900 s nos pares em que só ele estourou 180 s
         (Bateria A), para obter o tempo real.

RSS: pico exato via wait4()/ru_maxrss (wrapper build/medir_rss), sem amostragem.

uso: recuperar.py [R1|calib|R2|R3|todas]   (padrão: todas)
"""
import csv
import datetime
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(PROJECT, "benchmarks"))
from run_suite import check_parity  # noqa: E402
from profile_runner import parse_binary_stdout  # noqa: E402

EXE = os.path.join(PROJECT, "build", "pompeiu_hausdorff")
MEDIR = os.path.join(PROJECT, "build", "medir_rss")
# Dados do Thingi10K (~18 GB, ignorados pelo git). THINGI10K_DATA permite usar outra pasta.
DATA = os.environ.get("THINGI10K_DATA", os.path.join(PROJECT, "meshes", "thingi10k"))
OBJ = os.path.join(DATA, "obj")
RES = os.path.join(HERE, "resultados.csv")
OUT = os.path.join(HERE, "recuperacao.csv")
TOL, MAXF, NORM = "1e-4", "1000000", "1"
MOTORES = ["best_first", "idastar_fixed", "idastar_bisection"]
MEM_C = "200M"
SEED = 2026
FIELDS = ["benchmark", "par_id", "etapa", "bateria", "motor", "status", "paridade", "igual_original",
          "peak_rss_mb", "cgroup_peak_mb", "oom_kill", "wall_time_ms", "faces_A", "faces_B",
          "subdivided_faces", "ida_iterations", "lower", "upper_max", "dA", "bvh_time_ms",
          "bound_time_ms", "timeout_s", "erro", "timestamp"]


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def log(msg):
    print(f"[{now()}] {msg}", flush=True)


def append(row):
    novo = not os.path.exists(OUT)
    with open(OUT, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if novo:
            w.writeheader()
        w.writerow(row)
        fh.flush()
        os.fsync(fh.fileno())


def feitos():
    if not os.path.exists(OUT):
        return set()
    return {(r["benchmark"], int(r["par_id"]), r["etapa"], r["motor"]) for r in csv.DictReader(open(OUT))}


def rodar(a, b, motor, timeout_s, limite_mem):
    """Executa o binário sob medir_rss (e, se limite_mem, dentro de um cgroup)."""
    fd, saida = tempfile.mkstemp(prefix="medir_", suffix=".txt")
    os.close(fd)
    os.unlink(saida)
    cmd = [MEDIR, saida, EXE, a, b, TOL, MAXF, NORM, motor]
    if limite_mem:
        cmd = ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={limite_mem}",
               "-p", "MemorySwapMax=0", "-p", "OOMPolicy=continue", "--"] + cmd
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout_s)
        timed_out = False
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, err = p.communicate()
        timed_out = True
    wall_py = (time.perf_counter() - t0) * 1000
    m = {}
    if os.path.exists(saida):
        for ln in open(saida):
            k, _, v = ln.strip().partition("=")
            m[k] = v
        os.unlink(saida)
    r = {"wall_time_ms": float(m.get("wall_ms", wall_py)),
         "peak_rss_mb": float(m["maxrss_kb"]) / 1024 if "maxrss_kb" in m else float("nan"),
         "cgroup_peak_mb": float(m["cgroup_peak_bytes"]) / 2**20 if limite_mem and "cgroup_peak_bytes" in m else "",
         "oom_kill": m.get("cgroup_oom_kill", "") if limite_mem else "",
         "erro": ""}
    texto = f"{err}\n{out}"
    if timed_out:
        r.update(status="TIMEOUT", erro=f"excedeu {timeout_s:.0f} s")
        return r
    if not m:
        r.update(status="ERROR", erro=("medir_rss não gravou saída; " + texto.strip())[:200])
        return r
    oom = limite_mem and (int(m.get("cgroup_oom_kill", "0") or 0) > 0 or "bad_alloc" in texto)
    if m.get("exit") != "1":       # o binário retorna 1 em caso de sucesso (ver run_suite.py)
        r.update(status="OOM" if oom else "ERROR",
                 erro=(f"exit={m.get('exit')} signal={m.get('signal')} " + texto.strip())[:200])
        return r
    if oom:   # terminou mas houve oom_kill no cgroup: não deveria acontecer
        r["erro"] = "oom_kill no cgroup com saída normal"
    pr = parse_binary_stdout(out)
    if "lower" not in pr or "upper_max" not in pr:
        r.update(status="ERROR", erro="sem lower/upper_max na saída")
        return r
    it = re.search(r"ida_iterations\s*=\s*([0-9]+)", out)
    r.update(status="OK", lower=pr["lower"], upper_max=pr["upper_max"], dA=pr.get("dA", float("nan")),
             subdivided_faces=int(pr.get("subdivided_faces", 0)), bvh_time_ms=pr.get("bvh_time_ms", ""),
             bound_time_ms=pr.get("bound_time_ms", ""), ida_iterations=int(it.group(1)) if it else 0)
    return r


def carregar():
    d = pd.read_csv(RES)
    k = ["benchmark", "par_id"]
    A = d[(d.bateria == "A") & (d.repeticao == 1)].set_index(k + ["motor"]).unstack("motor")
    B = d[(d.bateria == "B") & (d.repeticao == 1)].set_index(k + ["motor"]).unstack("motor")
    return A, B


def conjuntos(A, B):
    r1 = A.index[((A.wall_time_ms < 20) | (A.peak_rss_mb <= 1)).any(axis=1)]
    ok = (A.status == "OK").all(axis=1)
    cand = A.index[ok & (A.wall_time_ms["best_first"].between(200, 3000)) & ~A.index.isin(r1)]
    rng = np.random.default_rng(SEED)
    calib = [cand[i] for i in sorted(rng.choice(len(cand), size=30, replace=False))]
    r2 = B.index[(B.status == "OOM").any(axis=1)]
    r3 = A.index[(A.status["idastar_fixed"] == "TIMEOUT") & (A.status["best_first"] == "OK")]
    # R2 dos mais leves para os mais pesados (resultado útil mais cedo)
    r2 = sorted(r2, key=lambda i: A.wall_time_ms.loc[i].sum())
    return {"R1": [(i, MOTORES) for i in r1], "calib": [(i, MOTORES) for i in calib],
            "R2": [(i, MOTORES) for i in r2], "R3": [(i, ["idastar_fixed"]) for i in r3]}


def executar(etapa, plano, A, keys):
    bat = "C" if etapa == "R2" else "A"
    timeout = 900.0 if etapa == "R3" else 180.0
    lim = MEM_C if etapa == "R2" else None
    pend = [(i, ms) for i, ms in plano if any((i[0], int(i[1]), etapa, m) not in keys for m in ms)]
    log(f"{etapa}: {len(plano)} pares, {len(pend)} pendentes (bateria {bat}, timeout {timeout:.0f} s, "
        f"limite {lim or 'nenhum'})")
    for n, ((bench, pid), ms) in enumerate(pend, 1):
        d = os.path.join(OBJ, f"{bench}_{pid}")
        a, b = os.path.join(d, "A.obj"), os.path.join(d, "B.obj")
        base_A = {"status": A.status["best_first"][(bench, pid)], "lower": A.lower["best_first"][(bench, pid)],
                  "upper_max": A.upper_max["best_first"][(bench, pid)]}
        for m in ms:
            if (bench, int(pid), etapa, m) in keys:
                continue
            r = rodar(a, b, m, timeout, lim)
            # paridade contra a baseline sem limite da Bateria A (resultado determinístico)
            if m == "best_first":
                r["paridade"] = "base" if r["status"] == "OK" else r["status"]
            else:
                r["paridade"] = check_parity(base_A, r, TOL, NORM)
            if r["status"] == "OK" and A.status[m][(bench, pid)] == "OK":
                r["igual_original"] = int(abs(r["lower"] - A.lower[m][(bench, pid)]) < 1e-12 and
                                          abs(r["upper_max"] - A.upper_max[m][(bench, pid)]) < 1e-12)
            else:
                r["igual_original"] = ""
            row = {f: r.get(f, "") for f in FIELDS}
            row.update(benchmark=bench, par_id=pid, etapa=etapa, bateria=bat, motor=m, timeout_s=timeout,
                       faces_A=int(A.faces_A[m][(bench, pid)]), faces_B=int(A.faces_B[m][(bench, pid)]),
                       timestamp=now())
            for f in ["peak_rss_mb", "cgroup_peak_mb", "wall_time_ms"]:
                if isinstance(row[f], float):
                    row[f] = f"{row[f]:.2f}"
            append(row)
            keys.add((bench, int(pid), etapa, m))
            log(f"  {etapa} {n}/{len(pend)} {bench}_{pid} {m:<18} {r['status']:<8} {r['paridade']:<12} "
                f"rss={row['peak_rss_mb']}MB t={r['wall_time_ms'] / 1000:.2f}s"
                + (f" igual={r['igual_original']}" if r['igual_original'] != "" else "")
                + (f" oom_kill={r['oom_kill']}" if lim else ""))
            if r.get("paridade") == "DIVERGENCE":
                log("  *** DIVERGENCIA ***")
    log(f"{etapa}: concluída")


def main():
    alvo = sys.argv[1] if len(sys.argv) > 1 else "todas"
    if not os.path.exists(MEDIR):
        subprocess.run(["gcc", "-O2", "-Wall", "-o", MEDIR, os.path.join(HERE, "medir_rss.c")], check=True)
    A, B = carregar()
    planos = conjuntos(A, B)
    keys = feitos()
    for etapa in (["R1", "calib", "R2", "R3"] if alvo == "todas" else [alvo]):
        executar(etapa, planos[etapa], A, keys)


if __name__ == "__main__":
    main()
