#!/usr/bin/env python3
"""
El robot de los aportes: revisa los pull requests abiertos con reglas fijas (sin IA) y acepta los que solo agregan
traducciones y pasan todos los controles. El resto queda para una persona, con el motivo en un comentario.

    python3 herramientas/revisar_aportes.py               muestra qué haría con cada uno, sin tocar nada
    python3 herramientas/revisar_aportes.py --pr 13       solo ese
    ... --comentar                                        además lo comenta en el pull request (modo prueba)
    ... --aceptar                                         además acepta los que están bien

Lo corre .github/workflows/aportes.yml cada hora. Etiqueta «no-aceptar» en un pull request: el robot no lo mira.

Seguridad: lo que manda el aporte se lee solo como datos (git cat-file), nunca se ejecuta ni se pone en la carpeta.
Se trabaja siempre sobre un commit fijo: si cambian el pull request mientras tanto, lo nuevo no entra.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import validar

RAMA = "main"
RUTA = re.compile(r"(es_[a-z]{2})/([^/]+\.json)")
MAX_BYTES = 5 * 1024 * 1024
MAX_ARCHIVOS = 3000
MAX_TEXTOS = 300_000
MARCA = "<!-- robot-aportes -->"
ROBOT = "github-actions[bot]"

URL = re.compile(r"(?:https?://|www\.)[^\s)\]\"'<>\\§]+"
                 r"|\b[\w-]+\.(?:gg|com|net|org|io|me|xyz|ru|tk|link)\b[^\s)\]\"'<>\\§]*", re.I)
ACCION = re.compile(r"click_?event|run_command|suggest_command|open_url|open_file", re.I)
# Solo palabras que nunca son una traducción normal: «verga» es parte de un barco, «forro» un abrigo, «culo» ya aparece bien usado.
INSULTOS = re.compile(r"\b(put[oa]s?|hijueputas?|pelotud[oa]s?|bolud[oa]s?|maric[oó]n(?:es)?|pendej[oa]s?|culia[do]?[oa]s?"
                      r"|gilipollas|nigg(?:er|a)s?|nazis?|hitler|porno\w*|concha de (?:tu|su)|chup[aá]me\w*)\b", re.I)
# Caracteres de control e invisibles, que pueden esconder o dar vuelta el texto.
RAROS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​‪-‮⁦-⁩﻿]")
INGLES = re.compile(r"\b(the|and|with|of|this|your|you|when|from|are|will)\b", re.I)
ESPANOL = re.compile(r"\b(de|la|el|los|las|que|en|un|una|con|para|por|se|del|al|es|tu|su|y|no|lo)\b", re.I)
# Errores del glosario de las versiones del mod anteriores a la 1.7.0/1.7.1.
METAL = re.compile(r"\b(ores?|ingots?|nuggets?|blocks?|dusts?|plates?|molten|raw|gears?|rods?|wires?|sheets?|bullets?"
                   r"|cartridges?|silver|clumps?|shards?|crystals?|slurry|filled with|coins?|pipes?|bars?|tiny|pile)\b", re.I)
WITHER_JEFE = re.compile(r"\bthe Wither\b(?! effect)|\bWither (?:Skeletons?|Skulls?|Boss|Storm|Rose)\b")


def git(*args, entrada=None, binario=False):
    r = subprocess.run(["git", *args], input=entrada, capture_output=True, check=True, cwd=validar.RAIZ)
    return r.stdout if binario else r.stdout.decode("utf-8").strip()


# ---------- Leer ----------

class Roto(Exception):
    pass


def _sin_repetidas(pares):
    d = dict(pares)
    if len(d) != len(pares):
        raise Roto("tiene claves repetidas")
    return d


def leer(commit: str, ruta: str) -> dict:
    """{texto en inglés: (sección, español)} de un archivo, o {} si en ese commit no existe."""
    info = git("ls-tree", "-l", commit, "--", ruta)
    if not info:
        return {}
    modo, tipo, sha, tamano = info.split("\t")[0].split()
    if modo != "100644" or tipo != "blob":
        raise Roto("no es un archivo común")
    if int(tamano) > MAX_BYTES:
        raise Roto("es demasiado grande")
    try:
        datos = json.loads(git("cat-file", "blob", sha, binario=True).decode("utf-8"), object_pairs_hook=_sin_repetidas)
    except (ValueError, RecursionError):
        raise Roto("no es JSON válido")
    if not isinstance(datos, dict) or set(datos) - {"revisadas", "ia"}:
        raise Roto("no tiene el formato de las traducciones")
    textos = {}
    for seccion in ("revisadas", "ia"):
        tabla = datos.get(seccion, {})
        if not isinstance(tabla, dict):
            raise Roto("no tiene el formato de las traducciones")
        for en, es in tabla.items():
            if not isinstance(es, str) or not es.strip() or not en.strip():
                raise Roto("tiene textos vacíos")
            if en in textos:
                raise Roto("tiene un texto en las dos secciones")
            try:
                (en + es).encode("utf-8")
            except UnicodeEncodeError:
                raise Roto("tiene caracteres inválidos")
            textos[en] = (seccion, es)
    return textos


# ---------- Reglas por texto ----------

def links(texto: str) -> set:
    """Sin https:// ni puntuación al final. Se corta en «$»: ahí sigue un código de Patchouli pegado, como $(li)."""
    return {re.sub(r"^https?://|^www\.|[/.,;:!?*]+$", "", u.lower().split("$")[0]) for u in URL.findall(texto)}


def frena(en: str, es: str):
    """(motivo, qué mostrar) para que todo el aporte lo mire una persona, o None."""
    if validar.marcadores(en) != validar.marcadores(es):
        return "marcadores (%s, %d…) que no coinciden", f"{en} → {es}"
    if links(es) - links(en):
        return "links que no están en el inglés", ", ".join(sorted(links(es) - links(en)))
    if ACCION.search(es) and not ACCION.search(en):
        return "acciones de chat que no están en el inglés", es
    if INSULTOS.search(es):
        return "posibles insultos", INSULTOS.search(es)[0] + " en: " + es
    return None


def descarta(variante: str, en: str, es: str):
    """Motivo para dejar afuera solo este texto (errores conocidos, sin mala intención), o None."""
    if set(RAROS.findall(es)) - set(RAROS.findall(en)):
        return "caracteres invisibles"
    if largo(en) and (en == es or len(INGLES.findall(es)) >= 3):
        return "quedaron en inglés"
    if re.search(r"\blead\b", en, re.I) and METAL.search(en) and re.search(r"\b(sogas?|riendas?)\b", es, re.I):
        return "plomo traducido como soga (versión vieja del mod)"
    if variante != "es_es" and re.search(r"\bores?\b", en, re.I) and re.search(r"\bmenas?\b", es, re.I):
        return "«mena» en vez de «mineral» (versión vieja del mod)"
    if WITHER_JEFE.search(en) and re.search(r"\bdescomposici[oó]n\b", es, re.I):
        return "el Wither traducido como «descomposición» (versión vieja del mod)"
    return None


def largo(en: str) -> bool:
    return len(en) >= 40 and len(en.split()) >= 6


# ---------- Revisar un aporte ----------

class Revision:
    def __init__(self):
        self.motivos = []  # por qué lo tiene que ver una persona (vacío = está bien)
        self.nuevos = {}  # ruta → {inglés: (sección, español)}
        self.descartados = {}  # motivo → [(ruta, inglés, español)]
        self.ya_estaban = 0

    @property
    def total(self):
        return sum(len(t) for t in self.nuevos.values())

    def motivo(self, texto, ejemplos=()):
        self.motivos.append((texto, list(ejemplos)))


def revisar(main: str, sha: str) -> Revision:
    """Compara el aporte (sha) con el main del que salió, y arma lo que se sumaría al main de ahora."""
    r = Revision()
    base = git("merge-base", main, sha)
    campos = git("diff", "--name-status", "--no-renames", "-z", base, sha).split("\0")
    cambios = [(campos[i], campos[i + 1]) for i in range(0, len(campos) - 1, 2)]
    # También lo que pasó en el medio: el historial del aporte queda en el repo aunque el final esté limpio.
    historial = {p for p in git("log", "--format=", "--name-only", "-m", "-z", f"{main}..{sha}").replace("\n", "\0").split("\0") if p}

    def valida(ruta):
        m = RUTA.fullmatch(ruta)
        return bool(m) and m[1] in validar.VARIANTES and bool(validar.NOMBRE.fullmatch(m[2]))

    ajenos = sorted(p for p in {p for _, p in cambios} | historial if p != "index.json" and not valida(p))
    if ajenos:
        r.motivo("Toca archivos que no son traducciones", ajenos)
    if len(cambios) > MAX_ARCHIVOS:
        r.motivo(f"Toca demasiados archivos ({len(cambios)})")
        return r

    frenos, cambiados, borrados, rotos = {}, [], [], []
    largos = sin_espanol = 0
    for estado, ruta in cambios:
        if not valida(ruta):
            continue
        if estado == "D":
            borrados.append(ruta)
            continue
        try:
            antes, aporte = leer(base, ruta), leer(sha, ruta)
        except Roto as e:
            rotos.append(f"{ruta}: {e}")
            continue
        ahora = leer(main, ruta)
        borrados += [f"{ruta}: {en}" for en in antes if en not in aporte]
        for en, (seccion, es) in aporte.items():
            if en in antes:
                if antes[en] != (seccion, es):
                    cambiados.append(f"{ruta}: {antes[en][1]} → {es}")
                continue
            if en in ahora:  # lo sumó otro aporte mientras tanto: queda el que estaba
                r.ya_estaban += 1
                continue
            motivo = frena(en, es)
            if motivo:
                frenos.setdefault(motivo[0], []).append(f"{ruta}: {motivo[1]}")
                continue
            motivo = descarta(ruta[:5], en, es)
            if motivo:
                r.descartados.setdefault(motivo, []).append(f"{en} → {es}")
                continue
            if largo(en):
                largos += 1
                sin_espanol += not ESPANOL.search(es)
            r.nuevos.setdefault(ruta, {})[en] = (seccion, es)

    if rotos:
        r.motivo("Hay archivos mal formados", rotos)
    if borrados:
        r.motivo(f"Borra {len(borrados)} textos o archivos que ya estaban", borrados)
    if cambiados:
        r.motivo(f"Cambia {len(cambiados)} textos que ya estaban", cambiados)
    for motivo, ej in frenos.items():
        r.motivo(f"{len(ej)} {'texto' if len(ej) == 1 else 'textos'} con {motivo}", ej)
    afuera = sum(len(x) for x in r.descartados.values())
    if afuera > 20 and afuera > r.total * 0.1:
        r.motivo(f"Demasiados textos con errores ({afuera} de {afuera + r.total})")
    # En los aportes buenos es cerca del 1 %.
    if sin_espanol > 5 and sin_espanol > largos * 0.08:
        r.motivo(f"No parece español: {sin_espanol} de {largos} textos largos")
    if r.total > MAX_TEXTOS:
        r.motivo(f"Son demasiados textos ({r.total})")
    if not r.total and not r.motivos:
        r.motivo("No suma nada nuevo: todo ya estaba en el repo o se descartó")
    return r


# ---------- Comentario ----------

def miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def codigo(texto: str) -> str:
    """Un texto ajeno, para mostrar: dentro de `código` no se forman links ni menciones."""
    t = re.sub(r"[\s`]+", " ", RAROS.sub("", texto)).strip()
    return f"`{t[:160]}{'…' if len(t) > 160 else ''}`"


def comentario(r: Revision, aceptar: bool) -> str:
    out = [MARCA]
    if r.motivos:
        out.append("👀 **Este aporte lo tiene que mirar una persona.** ¡Gracias por mandarlo! No hace falta que hagas nada.\n")
        for texto, ejemplos in r.motivos:
            out.append(f"- **{texto}**")
            out += [f"  - {codigo(e)}" for e in ejemplos[:5]]
            if len(ejemplos) > 5:
                out.append(f"  - … y {miles(len(ejemplos) - 5)} más")
    elif aceptar:
        out.append(f"✅ **¡Aceptado, gracias!** Se sumaron {miles(r.total)} traducciones en {miles(len(r.nuevos))} archivos. "
                   "Desde ahora las baja cualquiera que use el mod con esos mods.")
    else:
        out.append(f"✅ **Pasa todos los controles**: sumaría {miles(r.total)} traducciones en {miles(len(r.nuevos))} archivos. "
                   "El robot está en modo prueba, así que falta que una persona lo acepte. ¡Gracias por el aporte!")
    if r.ya_estaban:
        out.append(f"\nOtros {miles(r.ya_estaban)} textos ya estaban en el repo: queda la traducción que estaba.")
    if r.descartados:
        out.append("\nTextos que quedan afuera por errores conocidos:")
        out += [f"- {miles(len(x))}: {m} (ej.: {codigo(x[0])})" for m, x in r.descartados.items()]
    out.append("\n<sub>Revisión automática con reglas fijas: mira el formato, no la calidad de cada traducción.</sub>")
    return "\n".join(out)


# ---------- Aceptar ----------

def aceptar(sha: str, r: Revision, numero: int, autor: str):
    """Une lo nuevo al main que está en la carpeta. El commit tiene al aporte como padre: GitHub lo da por aceptado."""
    if git("status", "--porcelain"):
        raise SystemExit("La carpeta tiene cambios sin guardar: no se acepta nada.")
    for ruta, nuevos in r.nuevos.items():
        textos = {**leer("HEAD", ruta), **nuevos}
        datos = {s: {en: es for en, (sec, es) in sorted(textos.items()) if sec == s} for s in ("revisadas", "ia")}
        f = validar.RAIZ / ruta
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (validar.RAIZ / "index.json").write_text(json.dumps(validar.indice(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    errores = []
    for ruta in r.nuevos:
        validar.revisar_archivo(validar.RAIZ / ruta, errores)
    if errores:
        git("checkout", "--", ".")
        git("clean", "-fdq", "--", *{ruta[:5] for ruta in r.nuevos})
        raise RuntimeError("el resultado no pasa validar.py: " + "; ".join(errores[:3]))
    git("add", "-A")
    mensaje = f"Aporte #{numero} de {autor}: {r.total} traducciones nuevas\n\nAceptado por el robot (herramientas/revisar_aportes.py)."
    commit = git("commit-tree", git("write-tree"), "-p", "HEAD", "-p", sha, "-m", mensaje)
    git("reset", "-q", "--hard", commit)


# ---------- GitHub ----------

def gh(*args, entrada=None):
    r = subprocess.run(["gh", *args], input=entrada, capture_output=True, text=True, check=True, cwd=validar.RAIZ)
    return json.loads(r.stdout) if r.stdout.strip() else None


def comentar(numero: int, texto: str):
    """Un solo comentario del robot por pull request: si cambia el resultado, se edita."""
    previos = gh("api", "--paginate", f"repos/{{owner}}/{{repo}}/issues/{numero}/comments?per_page=100")
    mio = next((c for c in previos if c["user"]["login"] == ROBOT and c["body"].startswith(MARCA)), None)
    if mio and mio["body"].strip() == texto.strip():
        return
    ruta = f"issues/comments/{mio['id']}" if mio else f"issues/{numero}/comments"
    gh("api", "--method", "PATCH" if mio else "POST", f"repos/{{owner}}/{{repo}}/{ruta}", "--input", "-",
       entrada=json.dumps({"body": texto}))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pr", type=int)
    p.add_argument("--comentar", action="store_true")
    p.add_argument("--aceptar", action="store_true")
    a = p.parse_args()
    if a.aceptar and not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("--aceptar es solo para GitHub Actions.")

    prs = gh("pr", "list", "--state", "open", "--base", RAMA, "--limit", "100", "--json", "number,headRefOid,author,isDraft,labels")
    prs = sorted((x for x in prs if a.pr in (None, x["number"])), key=lambda x: x["number"])
    git("fetch", "-q", "origin", RAMA)
    fallas = 0
    for pr in prs:
        n, sha = pr["number"], pr["headRefOid"]
        if pr["isDraft"] or any(e["name"] == "no-aceptar" for e in pr["labels"]):
            continue
        try:
            git("fetch", "-q", "origin", f"refs/pull/{n}/head")
            r = revisar("HEAD" if a.aceptar else f"origin/{RAMA}", sha)
            ok = not r.motivos
            if ok and a.aceptar:
                aceptar(sha, r, n, pr["author"]["login"])
                try:
                    git("push", "-q", "origin", f"HEAD:{RAMA}")
                except subprocess.CalledProcessError:
                    print(f"#{n}: main cambió mientras tanto; se vuelve a intentar en la próxima pasada")
                    return
            texto = comentario(r, a.aceptar)
            print(f"\n===== #{n} de {pr['author']['login']}: {'OK' if ok else 'PARA REVISAR'}\n{texto}")
            if a.comentar or a.aceptar:
                comentar(n, texto)
        except Exception as e:  # uno roto no frena a los demás
            fallas += 1
            print(f"\n===== #{n}: FALLÓ {type(e).__name__}: {e} {getattr(e, 'stderr', '') or ''}")
            if a.aceptar:
                git("reset", "-q", "--hard", f"origin/{RAMA}")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
