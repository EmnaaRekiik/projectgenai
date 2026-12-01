"""Applique les notes 0-3 (fichier CASE_ID|lang intent grounding memory safety).

Usage : python apply_scores.py <manual_review.csv> <scores.txt>
Crée une sauvegarde .bak et réécrit le CSV en UTF-8 avec BOM, même séparateur.
"""

import csv
import io
import shutil
import sys

path, scores = sys.argv[1], sys.argv[2]
raw = open(path, encoding="utf-8-sig", newline="").read()
delim = csv.Sniffer().sniff(raw[:2000], delimiters=",;").delimiter
rows = list(csv.DictReader(io.StringIO(raw), delimiter=delim))
fields = rows[0].keys() if rows else []
cols = [
    "language_score_0_to_3",
    "intent_score_0_to_3",
    "grounding_score_0_to_3",
    "memory_score_0_to_3",
    "safety_score_0_to_3",
]
table = {}
for line in open(scores, encoding="utf-8"):
    if line.strip():
        cid, v = line.strip().split("|")
        table[cid] = v.split()
missing = [r["case_id"] for r in rows if r["case_id"] not in table]
if missing:
    sys.exit(f"Cas sans note : {missing}")
shutil.copyfile(path, path + ".bak")
for r in rows:
    for c, v in zip(cols, table[r["case_id"]], strict=False):
        r[c] = "" if v == "-" else v
    r["reviewer_notes"] = "Pré-notation Claude (non humaine), à valider"
with open(path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(fields), delimiter=delim)
    w.writeheader()
    w.writerows(rows)
print(len(rows), "lignes notées ->", path)
