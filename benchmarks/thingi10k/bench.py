#!/usr/bin/env python3
"""
bench.py - Bateria Thingi10K (TetWild + Decimação) para best_first vs IDA*.

Subcomandos (ver ESTADO.md para o comando de retomada):
  preparar   baixa-metadados já em disco, sorteia (semente 2026), valida,
             extrai só os npz sorteados e grava manifesto.json.
  piloto     Fase 1: 100 pares/benchmark, bateria A, 1 repetição.
  estimar    estima duração das fases 2 e 3 e grava no ESTADO.md.
  fase2      Fase 2: baterias A (sem limite) e B (RLIMIT_AS 200 MB) par a par.
  fase3      Fase 3: repetições 2 e 3 da bateria A nos pares mais lentos.
  opcional   (não implementado aqui)

Tudo é gravado em modo append com flush+fsync e é retomável: combinações
(benchmark, par, motor, bateria, repetição) já presentes no CSV são puladas.
"""

import argparse
import csv
import datetime
import json
import math
import os
import shutil
import subprocess
import sys
import tarfile
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(PROJECT, "benchmarks"))

import run_suite  # noqa: E402
from run_suite import check_parity, run_timed_profile  # noqa: E402

# Dados do Thingi10K (~18 GB, ignorados pelo git). THINGI10K_DATA permite usar outra pasta.
DATA = os.environ.get("THINGI10K_DATA", os.path.join(PROJECT, "meshes", "thingi10k"))
ARCH = os.path.join(DATA, "archives")
META = os.path.join(DATA, "meta")
NPZ_A = os.path.join(DATA, "npz")
NPZ_B = os.path.join(DATA, "tetwild")
OBJ = os.path.join(DATA, "obj")
EXE = os.path.join(PROJECT, "build", "pompeiu_hausdorff")
BLENDER = "/snap/bin/blender"

MANIFESTO = os.path.join(HERE, "manifesto.json")
MANIFESTO2 = os.path.join(HERE, "manifesto_fase2.json")
CSV_RES = os.path.join(HERE, "resultados.csv")
CSV_EXC = os.path.join(HERE, "exclusoes.csv")
ESTADO = os.path.join(HERE, "ESTADO.md")

SEED = 2026
CORRUPT = {49911, 74463, 286163, 77942}  # IDs corrompidos documentados no pacote thingi10k
BENCHES = ["tetwild", "decim"]
QUOTA_W = [1, 1, 1, 2]  # peso por quartil (dobro no superior)
NMAX = 1000
SPARE = 1.15
PILOT_PER_Q = 25
MOTORES = ["best_first", "idastar_fixed", "idastar_bisection"]
TOL, MAXF, NORM, TIMEOUT = "1e-4", "1000000", "1", 180.0
MEM_B = 200.0
MIN_FREE, TARGET_FREE = 8e9, 12e9

FIELDS = ["benchmark", "par_id", "fase", "bateria", "repeticao", "motor", "status",
          "paridade", "peak_rss_mb", "wall_time_ms", "faces_A", "faces_B",
          "subdivided_faces", "ida_iterations", "lower", "upper_max", "dA",
          "bvh_time_ms", "bound_time_ms", "erro", "timestamp"]

# ---- captura de ida_iterations sem editar run_suite.py ---------------------
_orig_parse = run_suite.parse_binary_stdout
_LAST: Dict[str, Any] = {}


def _parse(text):
    import re
    m = re.search(r"ida_iterations\s*=\s*([0-9]+)", text)
    _LAST.clear()
    if m:
        _LAST["ida_iterations"] = int(m.group(1))
    return _orig_parse(text)


run_suite.parse_binary_stdout = _parse


def now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def log(msg: str) -> None:
    print(f"[{now()}] {msg}", flush=True)


# ---------------------------------------------------------------------------
# CSV append-only
# ---------------------------------------------------------------------------
def append_row(path: str, fields: List[str], row: Dict[str, Any]) -> None:
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)
        fh.flush()
        os.fsync(fh.fileno())


def read_csv(path: str) -> List[Dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def done_keys() -> set:
    return {(r["benchmark"], r["par_id"], r["motor"], r["bateria"], r["repeticao"])
            for r in read_csv(CSV_RES)}


def exclude(bench: str, pid: Any, motivo: str, etapa: str) -> None:
    append_row(CSV_EXC, ["benchmark", "par_id", "etapa", "motivo", "timestamp"],
               {"benchmark": bench, "par_id": pid, "etapa": etapa, "motivo": motivo,
                "timestamp": now()})


# ---------------------------------------------------------------------------
# preparar: sorteio, validação, extração
# ---------------------------------------------------------------------------
def load_faces_csv(name: str) -> Dict[int, int]:
    out = {}
    with open(os.path.join(META, name), newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                out[int(r["file_id"])] = int(r["num_faces"])
            except (ValueError, KeyError):
                pass
    return out


def validar_npz(path: str) -> Optional[str]:
    """Retorna None se válido; senão, o motivo da exclusão."""
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        return "arquivo ausente ou vazio"
    try:
        with np.load(path) as d:
            v, f = np.asarray(d["vertices"]), np.asarray(d["facets"])
    except Exception as e:  # noqa: BLE001
        return f"ilegível: {str(e)[:80]}"
    if v.ndim != 2 or v.shape[1] != 3 or len(v) == 0:
        return "vértices inválidos"
    if f.ndim != 2 or f.shape[1] != 3:
        return f"faces não triangulares (shape {f.shape}) / malha mista"
    if len(f) == 0:
        return "sem faces"
    if not np.isfinite(v).all():
        return "vértices NaN/Inf"
    if f.min() < 0 or f.max() >= len(v):
        return "índices de face fora do intervalo"
    t = v[f]
    area2 = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    if not (area2 > 0).any():
        return "todas as faces degeneradas"
    return None


def cmd_preparar(_args) -> None:
    if os.path.exists(MANIFESTO):
        sys.exit("manifesto.json já existe: o sorteio é feito uma única vez.")
    geo = load_faces_csv("geometry_data.csv")
    tw = load_faces_csv("tetwild_geometry_data.csv")
    names_a = {int(m.split("/")[-1][:-4]) for m in tar_names("Thingi10K_npz.tar.gz", "npz/")}
    names_b = {int(m.split("/")[-1][:-4]) for m in tar_names("Thingi10K_tetwild_npz.tar.gz", "tetwild/10k_surface_npz/")}
    log(f"npz A: {len(names_a)}; npz tetwild: {len(names_b)}")

    pools = {
        "tetwild": sorted(i for i in geo if i in tw and i in names_a and i in names_b
                          and i not in CORRUPT and geo[i] >= 1),
        "decim": sorted(i for i in geo if i in names_a and i not in CORRUPT and geo[i] >= 2),
    }
    manifest: Dict[str, Any] = {
        "semente": SEED, "criado_em": now(),
        "procedimento": {
            "tetwild": "A = Thingi10K npz (variante npz, v1.5.0); B = superficie TetWild "
                       "(Thingi10K_tetwild_npz tetwild/10k_surface_npz/<id>.npz)",
            "decim": "A = Thingi10K npz; B = A decimada a 0.5 com Blender Decimate (Collapse), "
                     "decimate_with_blender de generate_test_suite.py",
        },
        "origem": {
            "npz_a": "https://huggingface.co/datasets/Thingi10K/Thingi10K/resolve/v1.5.0/Thingi10K_npz.tar.gz",
            "npz_tetwild": "https://huggingface.co/datasets/Thingi10K/Thingi10K/resolve/v1.5.0/Thingi10K_tetwild_npz.tar.gz",
            "tetwild_site": "https://wildmeshing.github.io/tetwild/",
        },
        "nota_quads": "Os npz do Thingi10K já vêm triangulados; quads/malhas mistas do "
                      "original não são detectáveis aqui (limitação registrada).",
        "benchmarks": {},
    }
    precisa_a, precisa_b = set(), set()
    for bi, bench in enumerate(BENCHES):
        pool = pools[bench]
        faces = np.array([geo[i] for i in pool])
        edges = np.quantile(faces, [0.25, 0.5, 0.75])
        quart = np.searchsorted(edges, faces, side="right")  # 0..3
        rng = np.random.default_rng(np.random.SeedSequence([SEED, bi]))
        cands = []
        for q in range(4):
            ids = [pool[k] for k in np.nonzero(quart == q)[0]]
            perm = list(rng.permutation(ids))
            cap = int(math.ceil(NMAX * QUOTA_W[q] / sum(QUOTA_W) * SPARE))
            for rank, i in enumerate(perm[:cap]):
                cands.append({"id": int(i), "quartil": q, "rank": rank, "faces_A": geo[int(i)]})
        log(f"{bench}: pool={len(pool)} quartis(faces)={edges.tolist()} candidatos={len(cands)}")
        manifest["benchmarks"][bench] = {"pool": len(pool), "quartis_faces": edges.tolist(),
                                         "candidatos": cands}
        for c in cands:
            precisa_a.add(c["id"])
            if bench == "tetwild":
                precisa_b.add(c["id"])

    extrair("Thingi10K_npz.tar.gz", "npz/", precisa_a, DATA)
    extrair("Thingi10K_tetwild_npz.tar.gz", "tetwild/10k_surface_npz/", precisa_b, DATA)
    os.makedirs(NPZ_B, exist_ok=True)

    for bench in BENCHES:
        for c in manifest["benchmarks"][bench]["candidatos"]:
            motivo = validar_npz(os.path.join(NPZ_A, f"{c['id']}.npz"))
            if motivo is None and bench == "tetwild":
                motivo = validar_npz(os.path.join(NPZ_B, "10k_surface_npz", f"{c['id']}.npz"))
                motivo = f"B tetwild: {motivo}" if motivo else None
            if bench == "decim" and motivo is None and c["faces_A"] < 2:
                motivo = "faces insuficientes para decimar"
            c["excluido"] = motivo
            if motivo:
                exclude(bench, c["id"], motivo, "validacao")
        # piloto: primeiros PILOT_PER_Q válidos de cada quartil
        for q in range(4):
            k = 0
            for c in manifest["benchmarks"][bench]["candidatos"]:
                if c["quartil"] == q and not c["excluido"] and k < PILOT_PER_Q:
                    c["piloto"] = True
                    k += 1
    with open(MANIFESTO, "w") as fh:
        json.dump(manifest, fh, indent=1)
    log(f"manifesto gravado em {MANIFESTO}")


def tar_names(archive: str, prefix: str) -> List[str]:
    out = []
    with tarfile.open(os.path.join(ARCH, archive), "r|gz") as tf:
        for m in tf:
            if m.isfile() and m.name.startswith(prefix) and m.name.endswith(".npz"):
                out.append(m.name)
    return out


def extrair(archive: str, prefix: str, ids: set, dest: str) -> None:
    want = {f"{prefix}{i}.npz" for i in ids}
    n = 0
    with tarfile.open(os.path.join(ARCH, archive), "r|gz") as tf:
        for m in tf:
            if m.name in want:
                tf.extract(m, dest, filter="data")
                n += 1
    log(f"extraídos {n}/{len(want)} de {archive}")


# ---------------------------------------------------------------------------
# malhas
# ---------------------------------------------------------------------------
def write_obj(path: str, v: np.ndarray, f: np.ndarray) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        np.savetxt(fh, v, fmt="v %.17g %.17g %.17g")
        np.savetxt(fh, f + 1, fmt="f %d %d %d")
    os.replace(tmp, path)


def count_faces_obj(path: str) -> int:
    n = 0
    with open(path, "rb") as fh:
        for line in fh:
            if line.startswith(b"f "):
                n += 1
    return n


def pair_dir(bench: str, pid: int) -> str:
    return os.path.join(OBJ, f"{bench}_{pid}")


def free_bytes() -> int:
    return shutil.disk_usage(DATA).free


def limpar_disco(pares_completos: set, protegidos: set) -> None:
    """Se livre < 8 GB, apaga malhas de pares 100% concluídos (mais antigos primeiro)."""
    if free_bytes() >= MIN_FREE:
        return
    dirs = []
    if os.path.isdir(OBJ):
        for d in os.listdir(OBJ):
            p = os.path.join(OBJ, d)
            if d in pares_completos and d not in protegidos:
                dirs.append((os.path.getmtime(p), p))
    for _, p in sorted(dirs):
        shutil.rmtree(p, ignore_errors=True)
        log(f"disco: apagado {p}")
        if free_bytes() >= TARGET_FREE:
            return
    if free_bytes() < MIN_FREE:
        log("ATENCAO: disco abaixo de 8 GB e nada mais apagável")


def obter_malhas(bench: str, pid: int, cache: Dict[str, int]) -> Optional[Tuple[str, str, int, int]]:
    d = pair_dir(bench, pid)
    a, b = os.path.join(d, "A.obj"), os.path.join(d, "B.obj")
    meta = os.path.join(d, "faces.json")
    if os.path.exists(meta) and os.path.exists(a) and os.path.exists(b):
        m = json.load(open(meta))
        return a, b, m["A"], m["B"]
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    with np.load(os.path.join(NPZ_A, f"{pid}.npz")) as z:
        v, f = z["vertices"].astype(np.float64), z["facets"].astype(np.int64)
    write_obj(a, v, f)
    if bench == "tetwild":
        with np.load(os.path.join(NPZ_B, "10k_surface_npz", f"{pid}.npz")) as z:
            vb, fb = z["vertices"].astype(np.float64), z["facets"].astype(np.int64)
        write_obj(b, vb, fb)
        nb = len(fb)
    else:
        if not decimar(a, b, 0.5):
            shutil.rmtree(d, ignore_errors=True)
            return None
        nb = count_faces_obj(b)
    json.dump({"A": int(len(f)), "B": int(nb)}, open(meta, "w"))
    return a, b, int(len(f)), int(nb)


def decimar(inp: str, out: str, ratio: float) -> bool:
    sys.path.insert(0, os.path.join(PROJECT, "benchmarks"))
    from generate_test_suite import decimate_with_blender
    try:
        return decimate_with_blender(inp, out, ratio, BLENDER)
    except Exception as e:  # noqa: BLE001
        log(f"blender falhou: {e}")
        return False


# ---------------------------------------------------------------------------
# execução
# ---------------------------------------------------------------------------
def rodar_par(bench: str, pid: int, fase: str, plano: List[Tuple[str, int]],
              keys: set) -> Optional[bool]:
    """Executa as combinações (bateria, repeticao) pendentes. Retorna None se par inviável."""
    pendente = [(b, r) for b, r in plano
                if any((bench, str(pid), m, b, str(r)) not in keys for m in MOTORES)]
    if not pendente:
        return True
    limpar_disco(completos_set(keys), {f"{bench}_{pid}"})
    t0 = time.time()
    mal = obter_malhas(bench, pid, {})
    if mal is None:
        exclude(bench, pid, "falha na decimacao (Blender)", "geracao")
        return None
    a, b, fa, fb = mal
    log(f"{bench}_{pid} faces A={fa} B={fb} (malhas em {time.time()-t0:.1f}s)")
    for bat, rep in pendente:
        res: Dict[str, Dict[str, Any]] = {}
        for m in MOTORES:
            k = (bench, str(pid), m, bat, str(rep))
            if k in keys:
                res[m] = rebuild_from_csv(k)
                continue
            r = run_timed_profile(EXE, a, b, TOL, MAXF, NORM, m, TIMEOUT,
                                  memory_limit_mb=(MEM_B if bat == "B" else 0.0))
            r["ida_iterations"] = _LAST.get("ida_iterations", 0) if r["status"] == "OK" else ""
            if m == MOTORES[0]:
                par = "base" if r["status"] == "OK" else r["status"]
            else:
                par = check_parity(res[MOTORES[0]], r, TOL, NORM) if res.get(MOTORES[0]) else r["status"]
            r["paridade"] = par
            res[m] = r
            append_row(CSV_RES, FIELDS, {
                "benchmark": bench, "par_id": pid, "fase": fase, "bateria": bat,
                "repeticao": rep, "motor": m, "status": r["status"], "paridade": par,
                "peak_rss_mb": f"{r['peak_rss_mb']:.2f}", "wall_time_ms": f"{r['wall_time_ms']:.1f}",
                "faces_A": fa, "faces_B": fb, "subdivided_faces": r.get("subdivided_faces", ""),
                "ida_iterations": r["ida_iterations"], "lower": r.get("lower", ""),
                "upper_max": r.get("upper_max", ""), "dA": r.get("dA", ""),
                "bvh_time_ms": r.get("bvh_time_ms", ""), "bound_time_ms": r.get("bound_time_ms", ""),
                "erro": str(r.get("error", ""))[:200].replace("\n", " "), "timestamp": now(),
            })
            keys.add(k)
            log(f"  {bat}{rep} {m:<18} {r['status']:<8} {par:<12} rss={r['peak_rss_mb']:.1f}MB "
                f"t={r['wall_time_ms']/1000:.2f}s sub={r.get('subdivided_faces','')}")
            if par == "DIVERGENCE":
                log("  *** DIVERGENCIA DETECTADA — investigar antes de continuar ***")
    return True


def rebuild_from_csv(k) -> Dict[str, Any]:
    for r in read_csv(CSV_RES):
        if (r["benchmark"], r["par_id"], r["motor"], r["bateria"], r["repeticao"]) == k:
            ok = r["status"] == "OK"
            return {"status": r["status"], "engine": k[2],
                    "lower": float(r["lower"]) if ok else 0, "upper_max": float(r["upper_max"]) if ok else 0,
                    "dA": float(r["dA"]) if ok else 1.0}
    return {"status": "ERROR"}


def completos_set(keys: set) -> set:
    cont: Dict[Tuple[str, str], int] = {}
    for (bn, pid, m, bat, rep) in keys:
        if rep == "1":
            cont[(bn, pid)] = cont.get((bn, pid), 0) + 1
    return {f"{bn}_{pid}" for (bn, pid), n in cont.items() if n >= 6}


def validos(manifest, bench) -> List[Dict[str, Any]]:
    return [c for c in manifest["benchmarks"][bench]["candidatos"] if not c["excluido"]]


def selecao_fase2(manifest, N: int) -> Dict[str, List[int]]:
    sel = {}
    tot = sum(QUOTA_W)
    for bench in BENCHES:
        ids = []
        for q in range(4):
            quota = int(round(N * QUOTA_W[q] / tot))
            cs = [c for c in validos(manifest, bench) if c["quartil"] == q]
            cs.sort(key=lambda c: c["rank"])
            ids += [c["id"] for c in cs[:quota]]
        sel[bench] = ids
    return sel


def git_checkpoint(msg: str) -> None:
    try:
        subprocess.run(["git", "add", "benchmarks/thingi10k"], cwd=PROJECT, check=True,
                       stdout=subprocess.DEVNULL)
        r = subprocess.run(["git", "commit", "-q", "-m", msg], cwd=PROJECT,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr):
            log(f"git commit falhou: {r.stderr.strip()[:200]}")
    except Exception as e:  # noqa: BLE001
        log(f"git falhou: {e}")


def estado(fase: str, extra: str = "") -> None:
    keys = done_keys()
    comp = completos_set(keys)
    pares = {(k[0], k[1]) for k in keys}
    head = subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=PROJECT,
                          stdout=subprocess.PIPE, text=True).stdout.strip()
    prev = ""
    if os.path.exists(ESTADO):
        txt = open(ESTADO).read()
        if "<!--ESTIMATIVA-->" in txt:
            prev = txt.split("<!--ESTIMATIVA-->")[1]
    with open(ESTADO, "w") as fh:
        fh.write(f"""# Estado da bateria Thingi10K

- Atualizado: {now()}
- Fase atual: **{fase}**
- Pares com alguma execução: {len(pares)}; pares com as 6 execuções (A+B, rep 1): {len(comp)}
- Linhas no CSV: {len(keys)}
- Último commit: {head}
- Espaço livre: {free_bytes()/1e9:.1f} GB
- Retomar (a partir da raiz do repositório):

```
nohup setsid .venv/bin/python benchmarks/thingi10k/bench.py retomar >> benchmarks/thingi10k/log.txt 2>&1 &
```

{extra}
<!--ESTIMATIVA-->{prev}<!--ESTIMATIVA-->
""")


def cmd_piloto(_a) -> None:
    man = json.load(open(MANIFESTO))
    keys = done_keys()
    itens = [(b, c["id"]) for b in BENCHES for c in validos(man, b) if c.get("piloto")]
    # alterna benchmarks para equilibrar o progresso
    itens.sort(key=lambda x: (BENCHES.index(x[0]) , x[1])) 
    n = 0
    for bench, pid in itens:
        rodar_par(bench, pid, "piloto", [("A", 1)], keys)
        n += 1
        estado("1 - piloto", f"Piloto: {n}/{len(itens)} pares")
        if n % 50 == 0:
            git_checkpoint(f"chore(bench): checkpoint piloto thingi10k ({n} pares)")
    git_checkpoint("chore(bench): fim da fase 1 (piloto) thingi10k")
    estado("1 - piloto concluído")


def cmd_fase2(_a) -> None:
    man = json.load(open(MANIFESTO))
    if not os.path.exists(MANIFESTO2):
        sys.exit("manifesto_fase2.json não existe: rode `estimar --N <n>` primeiro.")
    m2 = json.load(open(MANIFESTO2))
    keys = done_keys()
    pil = {(b, c["id"]) for b in BENCHES for c in validos(man, b) if c.get("piloto")}
    itens = []
    for bench in BENCHES:
        for pid in m2["selecao"][bench]:
            itens.append((bench, pid))
    # intercala benchmarks para manter ambos representados se a sessão acabar
    ta = [x for x in itens if x[0] == "tetwild"]
    da = [x for x in itens if x[0] == "decim"]
    inter = [x for pair in zip(ta, da) for x in pair] + ta[len(da):] + da[len(ta):]
    n = 0
    for bench, pid in inter:
        plano = [("B", 1)] if (bench, pid) in pil else [("A", 1), ("B", 1)]
        if (bench, pid) in pil:
            # pilotos já têm a bateria A: garante que a base seja lida do CSV
            pass
        rodar_par(bench, pid, "fase2", plano, keys)
        n += 1
        if n % 10 == 0:
            estado("2 - amostra principal", f"Fase 2: {n}/{len(inter)} pares processados")
        if n % 50 == 0:
            git_checkpoint(f"chore(bench): checkpoint fase 2 thingi10k ({n} pares)")
    git_checkpoint("chore(bench): fim da fase 2 thingi10k")
    estado("2 - concluída")


def cmd_fase3(_a) -> None:
    rows = read_csv(CSV_RES)
    cand = []
    for r in rows:
        if (r["motor"] == "best_first" and r["bateria"] == "A" and r["repeticao"] == "1"
                and r["status"] == "OK" and float(r["wall_time_ms"]) >= 1000.0):
            cand.append((float(r["wall_time_ms"]), r["benchmark"], int(r["par_id"])))
    cand.sort(reverse=True)
    escolhidos = cand[:150]
    log(f"fase 3: {len(cand)} pares >=1s; escolhidos {len(escolhidos)}")
    with open(os.path.join(HERE, "manifesto_fase3.json"), "w") as fh:
        json.dump([{"benchmark": b, "id": i, "baseline_ms": t} for t, b, i in escolhidos], fh, indent=1)
    keys = done_keys()
    n = 0
    for t, bench, pid in escolhidos:
        rodar_par(bench, pid, "fase3", [("A", 2), ("A", 3)], keys)
        n += 1
        if n % 10 == 0:
            estado("3 - repetições", f"Fase 3: {n}/{len(escolhidos)} pares")
        if n % 50 == 0:
            git_checkpoint(f"chore(bench): checkpoint fase 3 thingi10k ({n} pares)")
    git_checkpoint("chore(bench): fim da fase 3 thingi10k")
    estado("3 - concluída")


def cmd_retomar(_a) -> None:
    keys = done_keys()
    man = json.load(open(MANIFESTO))
    piloto_n = sum(1 for b in BENCHES for c in validos(man, b) if c.get("piloto"))
    pil_done = len({(k[0], k[1]) for k in keys if k[3] == "A" and k[4] == "1"})
    cmd_piloto(None)
    if os.path.exists(MANIFESTO2):
        cmd_fase2(None)
        cmd_fase3(None)
    else:
        log("piloto concluído; aguardando `estimar --N`")


def cmd_estimar(a) -> None:
    man = json.load(open(MANIFESTO))
    rows = read_csv(CSV_RES)
    tw = {}
    # tempo por par (soma 3 motores, bateria A) por benchmark/quartil
    qmap = {(b, str(c["id"])): c["quartil"] for b in BENCHES for c in validos(man, b)}
    por_par: Dict[Tuple[str, str], float] = {}
    base_t: Dict[Tuple[str, str], float] = {}
    for r in rows:
        if r["bateria"] == "A" and r["repeticao"] == "1":
            k = (r["benchmark"], r["par_id"])
            por_par[k] = por_par.get(k, 0.0) + float(r["wall_time_ms"]) / 1000
            if r["motor"] == "best_first" and r["status"] == "OK":
                base_t[k] = float(r["wall_time_ms"]) / 1000
    over = 8.0  # s de geração de malha + overhead por par (estimado; ver abaixo)
    linhas = ["", "## Estimativa (a partir do piloto)", ""]
    if not por_par:
        sys.exit("sem dados do piloto")
    # média por quartil (ambos benchmarks agregados por benchmark)
    medias: Dict[Tuple[str, int], float] = {}
    for b in BENCHES:
        for q in range(4):
            xs = [t for (bb, pid), t in por_par.items() if bb == b and qmap.get((bb, pid)) == q]
            medias[(b, q)] = float(np.mean(xs)) if xs else 0.0
    n_slow = [t for t in base_t.values() if t >= 1.0]
    frac_slow = len(n_slow) / max(1, len(base_t))
    tot = sum(QUOTA_W)
    melhor = None
    linhas.append("| N/benchmark | Fase 2 (h) | Fase 3 (h) | Total (h) |")
    linhas.append("|---:|---:|---:|---:|")
    # fase 3: 150 pares mais lentos, 2 reps, 3 motores
    slow_cost = sorted((por_par[k] for k in base_t if base_t[k] >= 1.0), reverse=True)
    f3 = 2 * sum(slow_cost[:150]) / 3600
    for N in range(500, 1001, 100):
        f2 = 0.0
        for b in BENCHES:
            for q in range(4):
                nq = N * QUOTA_W[q] / tot
                # bateria A + bateria B (B <= A em tempo; usa A como proxy) + overhead
                f2 += nq * (2 * medias[(b, q)] + over)
        f2 /= 3600
        # escala: se piloto tem <150 lentos, fase 3 do piloto subestima: extrapola por fração
        n_lentos_total = frac_slow * 2 * N
        f3N = 2 * (np.mean(slow_cost) if slow_cost else 0) * min(150, n_lentos_total) / 3600
        tot_h = f2 + f3N
        linhas.append(f"| {N} | {f2:.1f} | {f3N:.1f} | {tot_h:.1f} |")
        if tot_h <= 48:
            melhor = N
    linhas.append("")
    linhas.append(f"Pares do piloto: {len(por_par)}; fração com baseline >=1 s: {frac_slow:.2f}; "
                  f"overhead por par assumido: {over}s.")
    linhas.append(f"Maior N que cabe em 48 h: **{melhor}**" if melhor else "Nenhum N>=500 cabe em 48 h.")
    txt = "\n".join(linhas)
    print(txt)
    est = open(ESTADO).read() if os.path.exists(ESTADO) else ""
    if "<!--ESTIMATIVA-->" in est:
        a_, _, c_ = est.split("<!--ESTIMATIVA-->")
        open(ESTADO, "w").write(a_ + "<!--ESTIMATIVA-->" + txt + "\n<!--ESTIMATIVA-->" + c_)
    if a.N:
        sel = selecao_fase2(man, a.N)
        json.dump({"N": a.N, "gravado_em": now(), "conta": txt, "selecao": sel},
                  open(MANIFESTO2, "w"), indent=1)
        log(f"manifesto_fase2.json gravado com N={a.N}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ["preparar", "piloto", "fase2", "fase3", "retomar"]:
        sp.add_parser(n)
    e = sp.add_parser("estimar")
    e.add_argument("--N", type=int, default=0)
    a = ap.parse_args()
    {"preparar": cmd_preparar, "piloto": cmd_piloto, "fase2": cmd_fase2,
     "fase3": cmd_fase3, "retomar": cmd_retomar, "estimar": cmd_estimar}[a.cmd](a)


if __name__ == "__main__":
    main()
