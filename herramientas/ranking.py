#!/usr/bin/env python3
"""
Arma los datos de la página de la comunidad (pagina/): quién trajo qué, sacado del historial de main.

    python3 herramientas/ranking.py            muestra la tabla
    python3 herramientas/ranking.py _sitio     arma la página lista para publicar en esa carpeta

Cómo se cuenta:
- Cada texto es de quien lo sumó primero y mientras siga en el repo: si un aporte se deshace, deja de contar.
- Un mod (en una variante) cuenta para quien lo trajo primero, y para quien le haya sumado 10 textos o más.
- El mismo mod en dos variantes son dos traducciones ("mods" en las filas) y un solo mod ("distintos").
- Gana quien tiene más traducciones; si empatan, quien sumó más textos.
- En un mes cuenta lo que entró a main ese mes.
Quien no quiera aparecer va en herramientas/sin_ranking.txt (un usuario por renglón).
"""
import json
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import validar

MINIMO = 10
RUTA = re.compile(r"es_[a-z]{2}/[^/]+\.json")
USUARIO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
AUTOR = [re.compile(r"Aporte #\d+ de ([^\s:]+):"),  # los que acepta el robot
         re.compile(r"Merge pull request #\d+ from ([^/\s]+)/"),  # el botón de GitHub
         re.compile(r"Merge pull request #\d+ de (\S+)")]  # unidos a mano
NOREPLY = re.compile(r"(?:\d+\+)?([A-Za-z0-9-]+)@users\.noreply\.github\.com")


def git(*args) -> str:
    return subprocess.run(["git", *args], capture_output=True, check=True, cwd=validar.RAIZ).stdout.decode("utf-8")


class Lector:
    """Lee archivos de cualquier commit con un solo proceso de git (uno por archivo tardaba minutos)."""

    def __enter__(self):
        self.p = subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=validar.RAIZ)
        return self

    def __exit__(self, *_):
        self.p.stdin.close()
        self.p.stdout.close()
        self.p.wait()

    def claves(self, commit: str, ruta: str) -> set:
        self.p.stdin.write(f"{commit}:{ruta}\n".encode())
        self.p.stdin.flush()
        cabeza = self.p.stdout.readline().split()
        if cabeza[-1] == b"missing":
            return set()
        datos = json.loads(self.p.stdout.read(int(cabeza[-1])))
        self.p.stdout.read(1)
        return set(datos.get("revisadas") or {}) | set(datos.get("ia") or {})


def autor(asunto: str, correo: str) -> str:
    for patron in AUTOR:
        m = patron.match(asunto)
        if m and USUARIO.fullmatch(m[1]):
            return m[1]
    m = NOREPLY.fullmatch(correo)
    return m[1] if m else ""


def historial():
    """{ruta: {texto: (persona, mes)}} con lo que hay hoy, y {ruta: (persona, fecha)} de quien trajo cada archivo."""
    textos, pioneros = {}, {}
    with Lector() as leer:
        for linea in git("log", "--first-parent", "--reverse", "--format=%H%x09%cs%x09%ae%x09%s", "HEAD").splitlines():
            commit, fecha, correo, asunto = linea.split("\t", 3)
            quien = autor(asunto, correo)
            campos = git("diff-tree", "--root", "-r", "--no-commit-id", "--name-status", "--no-renames", "-z",
                         *([f"{commit}^1", commit] if textos else [commit])).split("\0")
            for estado, ruta in zip(campos[::2], campos[1::2]):
                if not RUTA.fullmatch(ruta):
                    continue
                if estado == "D":
                    textos.pop(ruta, None)
                    pioneros.pop(ruta, None)
                    continue
                hay = leer.claves(commit, ruta)
                antes = textos.get(ruta, {})
                if ruta not in textos:
                    pioneros[ruta] = (quien, fecha)
                textos[ruta] = {t: antes.get(t) or (quien, fecha[:7]) for t in hay}
    return textos, pioneros


def cuentan(aportes: dict, pionero: tuple, mes=None) -> dict:
    """{persona: textos} de quienes cuentan un archivo: lo trajeron o le sumaron 10 textos o más (en ese mes, si se pide)."""
    n = Counter(q for q, m in aportes.values() if q and mes in (None, m))
    return {q: c for q, c in n.items() if c >= MINIMO or (q == pionero[0] and mes in (None, pionero[1][:7]))}


def tabla(textos, pioneros, mes=None) -> list:
    """[{u, mods, distintos, textos}] ordenada. mes = "2026-12" para contar solo lo de ese mes."""
    mods, distintos, total = Counter(), defaultdict(set), Counter()
    for ruta, t in textos.items():
        total.update(q for q, m in t.values() if mes in (None, m))
        for quien in cuentan(t, pioneros[ruta], mes):
            mods[quien] += 1
            distintos[quien].add(ruta[6:])
    filas = [{"u": q, "mods": mods[q], "distintos": len(distintos[q]), "textos": total[q]} for q in total if q]
    return sorted(filas, key=lambda f: (-f["mods"], -f["textos"], f["u"].lower()))


def datos() -> dict:
    textos, pioneros = historial()
    f = validar.RAIZ / "herramientas" / "sin_ranking.txt"
    ocultos = {x.strip().lower() for x in f.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")} if f.exists() else set()
    visible = lambda q: "" if q.lower() in ocultos else q
    textos = {r: {t: (visible(q), m) for t, (q, m) in d.items()} for r, d in textos.items()}
    pioneros = {r: (visible(q), fecha) for r, (q, fecha) in pioneros.items()}
    meses = sorted({m for d in textos.values() for _, m in d.values()}, reverse=True)
    archivos = []
    for ruta in sorted(textos):
        pionero, fecha = pioneros[ruta]
        # [mod, variante, textos, quién lo trajo, cuándo, quiénes cuentan ese mod, {mes: quiénes lo cuentan ese mes}]
        por_mes = {m: sorted(cuentan(textos[ruta], pioneros[ruta], m)) for m in sorted({m for _, m in textos[ruta].values()})}
        archivos.append([ruta[6:-5], ruta[:5], len(textos[ruta]), pionero, fecha, sorted(cuentan(textos[ruta], pioneros[ruta])),
                         {m: q for m, q in por_mes.items() if q}])
    variantes = defaultdict(Counter)
    for d, v in ((textos[r], r[:5]) for r in textos):
        for q, _ in d.values():
            variantes[q][v] += 1
    return {"total": sum(map(len, textos.values())), "historico": tabla(textos, pioneros),
            "meses": {m: tabla(textos, pioneros, m) for m in meses},
            "variantes": {q: [v for v, _ in c.most_common()] for q, c in sorted(variantes.items()) if q},
            "archivos": archivos}


def main():
    d = datos()
    if len(sys.argv) > 1:
        sitio = Path(sys.argv[1]).resolve()
        shutil.copytree(validar.RAIZ / "pagina", sitio, dirs_exist_ok=True, ignore=shutil.ignore_patterns("package.json"))
        (sitio / "datos.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{sitio}: {d['total']} textos, {len(d['archivos'])} archivos, {len(d['historico'])} personas")
        return
    for i, f in enumerate(d["historico"], 1):
        print(f"{i:3} {f['u']:25} {f['mods']:6} traducciones {f['distintos']:6} mods {f['textos']:8} textos")


if __name__ == "__main__":
    main()
