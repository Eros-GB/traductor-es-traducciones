#!/usr/bin/env python3
"""
Actualiza pagina/nombres.json: el nombre real de cada mod («ae2» → «Applied Energistics 2»), para mostrarlo y buscarlo.

    python3 herramientas/nombres.py <carpeta con modpacks>

Salen de los jars de esa carpeta. Los que no están se buscan en Modrinth, y de ahí solo se acepta el nombre que es
el mismo id mejor escrito («adaptivetooltips» → «Adaptive Tooltips»): otro mod puede tener ese id como dirección.
Lo que ya estaba en el archivo no se pierde, así que también se puede corregir a mano.
"""
import io
import json
import re
import sys
import tomllib
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import validar

ARCHIVO = validar.RAIZ / "pagina" / "nombres.json"
BASURA = re.compile("§.|[\u2600-\u27bf\ufe0f\U0001f000-\U0001faff]")  # códigos de color y emojis


def ids() -> set:
    """Los mods que hay en el repo, y los de cada libro («@guideme__ae2__guide» → «ae2»)."""
    todos = set()
    for f in validar.RAIZ.glob("es_*/*.json"):
        partes = f.stem[1:].split("__")
        todos.add(f.stem if f.stem[0] != "@" else partes[1] if len(partes) > 1 else partes[0])
    return todos


def limpio(nombre) -> str:
    """El nombre listo para mostrar, o "" si no sirve (vacío, larguísimo o con una variable sin reemplazar)."""
    nombre = " ".join(BASURA.sub("", nombre).split()) if isinstance(nombre, str) else ""
    return "" if len(nombre) > 80 or "${" in nombre else nombre


def del_jar(jar: zipfile.ZipFile, nombres: dict, nivel=0):
    for ruta in jar.namelist():
        try:
            if ruta in ("META-INF/mods.toml", "META-INF/neoforge.mods.toml"):
                hallados = [(m.get("modId"), m.get("displayName")) for m in tomllib.loads(jar.read(ruta).decode("utf-8", "replace")).get("mods", [])]
            elif ruta == "fabric.mod.json":
                m = json.loads(jar.read(ruta).decode("utf-8", "replace"), strict=False)
                hallados = [(m.get("id"), m.get("name"))]
            elif ruta.endswith(".jar") and nivel < 2:
                del_jar(zipfile.ZipFile(io.BytesIO(jar.read(ruta))), nombres, nivel + 1)
                continue
            else:
                continue
        except (ValueError, AttributeError, zipfile.BadZipFile) as e:
            print(f"  salteado {jar.filename or 'jar interno'} → {ruta}: {e}", file=sys.stderr)
            continue
        for id_, nombre in hallados:
            if id_ and limpio(nombre):
                nombres.setdefault(id_, limpio(nombre))


def de_modrinth(faltan: list) -> dict:
    compacto = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    nombres = {}
    for i in range(0, len(faltan), 100):
        tanda = {compacto(x): x for x in faltan[i:i + 100]}
        slugs = sorted({s for x in tanda.values() for s in (x, x.replace("_", "-"))})
        pedido = urllib.request.Request("https://api.modrinth.com/v2/projects?" + urllib.parse.urlencode({"ids": json.dumps(slugs)}),
                                        headers={"User-Agent": "traductor-es-traducciones"})
        with urllib.request.urlopen(pedido, timeout=30) as r:
            for p in json.load(r):
                titulo = limpio(p.get("title"))
                if titulo and compacto(titulo) in tanda:
                    nombres[tanda[compacto(titulo)]] = titulo
    return nombres


def main():
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit(__doc__)
    nombres = json.loads(ARCHIVO.read_text(encoding="utf-8")) if ARCHIVO.exists() else {}
    for ruta in sorted(Path(sys.argv[1]).rglob("mods/*.jar")):
        try:
            with zipfile.ZipFile(ruta) as jar:
                del_jar(jar, nombres)
        except (OSError, zipfile.BadZipFile) as e:
            print(f"  salteado {ruta.name}: {e}", file=sys.stderr)
    buscados = ids()
    nombres = {k: v for k, v in nombres.items() if k in buscados}
    locales = len(nombres)
    nombres.update(de_modrinth(sorted(buscados - set(nombres))))
    ARCHIVO.write_text(json.dumps(dict(sorted(nombres.items())), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{len(nombres)} de {len(buscados)} mods con nombre ({len(nombres) - locales} de Modrinth)")


if __name__ == "__main__":
    main()
