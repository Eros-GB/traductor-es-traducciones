#!/usr/bin/env python3
"""
Los pedidos de mods (issues con la etiqueta «pedido»): si el mod ya está en ese español, avisa y cierra el pedido.
Si hay otro igual abierto antes, manda ahí los votos y cierra el nuevo.

    python3 herramientas/pedidos.py             muestra qué haría
    python3 herramientas/pedidos.py --aplicar   comenta y cierra (lo corre .github/workflows/pedidos.yml)

Cada pedido se contesta una sola vez: si una persona lo vuelve a abrir, el robot no insiste.
"""
import json
import re
import sys

import validar
from revisar_aportes import ROBOT, gh

MARCA = "<!-- robot-pedidos -->"
PAGINA = "https://luchomart.github.io/traductor-es-traducciones/"
PAISES = {"Argentina": "es_ar", "México": "es_mx", "España": "es_es", "Chile": "es_cl", "Uruguay": "es_uy", "Venezuela": "es_ve", "Ecuador": "es_ec"}
LINK = re.compile(r"https?://(?:www\.)?(?:curseforge\.com/minecraft/mc-mods|modrinth\.com/mod)/([a-z0-9_-]+)", re.I)


def compacto(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def campos(cuerpo: str) -> dict:
    """Las respuestas del formulario: «### Pregunta» y abajo lo que escribió."""
    partes = re.split(r"^### (.+)$", (cuerpo or "").replace("\r", ""), flags=re.M)
    return {k.strip(): "" if v.strip() == "_No response_" else v.strip() for k, v in zip(partes[1::2], partes[2::2])}


def leer(issue: dict) -> tuple:
    """(nombres posibles del mod, variante). Vacío si no se entiende: lo mira una persona."""
    c = campos(issue["body"])
    nombres = {compacto(c.get("Mod", ""))}
    m = LINK.search(c.get("Link del mod", ""))
    if m:
        nombres.add(compacto(m[1]))
    return {n for n in nombres if len(n) >= 2}, PAISES.get(c.get("Español de", ""))


def hay() -> dict:
    """{(nombre compacto, variante): textos} de los mods traducidos (sin los libros)."""
    out = {}
    for f in validar.RAIZ.glob("es_*/*.json"):
        if f.name[0] != "@":
            d = json.loads(f.read_text(encoding="utf-8"))
            out[compacto(f.stem), f.parent.name] = len(d.get("ia") or {}) + len(d.get("revisadas") or {})
    return out


def decidir(issues: list, traducidos: dict) -> list:
    """[(número, comentario, motivo de cierre)] de los pedidos que se pueden contestar. issues: abiertos, del más viejo al más nuevo."""
    salida, vistos = [], {}
    for i in issues:
        nombres, variante = leer(i)
        if not nombres or not variante:
            continue
        textos = max((traducidos.get((n, variante), 0) for n in nombres), default=0)
        pais = next(p for p, v in PAISES.items() if v == variante)
        if textos:
            salida.append((i["number"], f"🎉 **Ya está en español ({pais})**: {textos} {'texto' if textos == 1 else 'textos'}.\n\n"
                           f"- Con el mod Traductor ES: se baja solo la próxima vez que abras el juego.\n"
                           f"- Sin instalar nada: [bajá el paquete de recursos]({PAGINA}paquete.html).\n\n"
                           "Si no es el mod que pediste, o le falta mucho, volvé a abrir este pedido y contalo.", "completed"))
            continue
        antes = next((vistos[n, variante] for n in nombres if (n, variante) in vistos), None)
        if antes:
            salida.append((i["number"], f"Ya hay un pedido igual: #{antes}. Votalo ahí con 👍, así queda más arriba en la lista. ¡Gracias!", "not_planned"))
            continue
        for n in nombres:
            vistos[n, variante] = i["number"]
    return salida


def contestado(numero: int) -> bool:
    comentarios = gh("api", "--paginate", f"repos/{{owner}}/{{repo}}/issues/{numero}/comments?per_page=100")
    return any(c["user"]["login"] == ROBOT and c["body"].startswith(MARCA) for c in comentarios)


def main():
    issues = gh("api", "--paginate", "repos/{owner}/{repo}/issues?labels=pedido&state=open&sort=created&direction=asc&per_page=100")
    issues = [i for i in issues if "pull_request" not in i]
    for numero, texto, motivo in decidir(issues, hay()):
        if contestado(numero):
            continue
        print(f"#{numero} ({motivo}): {texto.splitlines()[0]}")
        if "--aplicar" in sys.argv:
            gh("api", "--method", "POST", f"repos/{{owner}}/{{repo}}/issues/{numero}/comments", "--input", "-",
               entrada=json.dumps({"body": f"{MARCA}\n{texto}"}))
            gh("api", "--method", "PATCH", f"repos/{{owner}}/{{repo}}/issues/{numero}", "-f", "state=closed", "-f", f"state_reason={motivo}")
    print(f"{len(issues)} pedidos abiertos revisados")


if __name__ == "__main__":
    main()
