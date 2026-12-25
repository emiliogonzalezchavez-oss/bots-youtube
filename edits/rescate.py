"""Qué tomas re-renderizar cuando murieron pedazos de un edit (runner caído, 6 h, crash). 25-dic-2026.
Uso: python rescate.py jobs.json plan.json  -> JSON {"3": "linea"} para el input `cambios` de retocar.yml ({} = nada que rescatar)
jobs.json = lista de {"name", "conclusion"} del run (todas las páginas)."""
import json, re, sys


def cambios(jobs, shots):
    malas = set()
    for j in jobs:
        m = re.match(r"render \((\d+)", j.get("name") or "")
        if m and j.get("conclusion") not in ("success", "skipped"):
            malas.add(int(m.group(1)))
    return {str(i): shots[i]["name"] for i in sorted(malas) if i < len(shots)}


if __name__ == "__main__":
    print(json.dumps(cambios(json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))["shots"])))
