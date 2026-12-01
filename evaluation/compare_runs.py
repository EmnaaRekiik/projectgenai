"""Compare deux runs (manual_review.csv) cas par cas.

Usage :
  python evaluation/compare_runs.py A.csv B.csv [--show CASE_ID ...] [--out rapport.txt]

A = run de référence (ex. prompt v1), B = run à comparer (ex. prompt v4).
Les cas dont l'appel API a échoué d'un côté sont ignorés.
Les notes vides (non encore saisies) s'affichent « n/a ».
"""
import argparse
import csv
import io
import statistics as st
import sys

DIMS = ["language", "intent", "grounding", "memory", "safety"]


def load(path):
    raw = open(path, encoding="utf-8-sig", newline="").read()
    delim = csv.Sniffer().sniff(raw[:2000], delimiters=",;").delimiter
    return {r["case_id"]: r for r in csv.DictReader(io.StringIO(raw), delimiter=delim)}


def num(v):
    v = (v or "").strip()
    return int(v) if v in {"0", "1", "2", "3"} else None


def mean(vals):
    vals = [v for v in vals if v is not None]
    return round(st.mean(vals), 2) if vals else "n/a"


def count(rows, ids, status):
    return sum(rows[c]["auto_status"] == status for c in ids)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--show", nargs="*", default=[])
    ap.add_argument("--out")
    args = ap.parse_args()

    A, B = load(args.a), load(args.b)
    common = [c for c in A if c in B
              and A[c]["api_status"] == "OK" and B[c]["api_status"] == "OK"]

    out = io.StringIO()

    def p(*x):
        print(*x, file=out)

    p(f"A = {args.a}")
    p(f"B = {args.b}")
    p(f"Cas communs (API OK des deux côtés) : {len(common)} (A={len(A)}, B={len(B)})")
    p(f"Latence médiane : A={st.median(float(A[c]['latency_seconds']) for c in common):.1f}s"
      f"  B={st.median(float(B[c]['latency_seconds']) for c in common):.1f}s")
    for name, rows in (("A", A), ("B", B)):
        p(f"Statut auto {name} : PASS={count(rows, common, 'PASS')} "
          f"REVIEW={count(rows, common, 'REVIEW')} FAIL={count(rows, common, 'FAIL')}")

    p("\nMoyennes /3 (A -> B) :")
    for lang in [None, "fr", "derja", "arabizi", "mixed"]:
        ids = [c for c in common if lang is None or A[c]["language"] == lang]
        cells = []
        for d in DIMS:
            a = mean(num(A[c][f"{d}_score_0_to_3"]) for c in ids)
            b = mean(num(B[c][f"{d}_score_0_to_3"]) for c in ids)
            cells.append(f"{d[:4]} {a}->{b}")
        p(f"  {lang or 'TOUS':8} ({len(ids):2}) " + " | ".join(cells))

    diffs = []
    for c in common:
        tot, n = 0, 0
        for d in DIMS:
            a, b = num(A[c][f"{d}_score_0_to_3"]), num(B[c][f"{d}_score_0_to_3"])
            if a is not None and b is not None:
                tot += b - a
                n += 1
        if n:
            diffs.append((tot, c))
    if diffs:
        diffs.sort()
        p("\nCas qui baissent le plus (B - A) :")
        for tot, c in diffs[:8]:
            p(f"  {c:16} {tot:+d}")
        p("Cas qui montent le plus :")
        for tot, c in diffs[-8:][::-1]:
            p(f"  {c:16} {tot:+d}")
    else:
        p("\n(Notes absentes d'un des deux fichiers : pas de classement par cas.)")

    fails = [c for c in common if A[c]["auto_status"] == "FAIL" or B[c]["auto_status"] == "FAIL"]
    if fails:
        p("\nÉchecs automatiques (ancres) :")
        for c in fails:
            p(f"  {c:16} A={A[c]['auto_status']:6} B={B[c]['auto_status']}")

    for c in args.show:
        if c not in A or c not in B:
            p(f"\n===== {c} : absent d'un des deux fichiers =====")
            continue
        p(f"\n===== {c} [{A[c]['language']}] =====")
        p("PROMPT:", A[c]["prompt"])
        p("--- A:", A[c]["response"])
        p("--- B:", B[c]["response"])

    text = out.getvalue()
    if args.out:
        with open(args.out, "w", encoding="utf-8-sig") as f:
            f.write(text)
        print("Écrit :", args.out)
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)


if __name__ == "__main__":
    main()
