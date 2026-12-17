"""Un repo de git de mentira para las pruebas."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import validar

BASE = {"revisadas": {"Drive": "Unidad"}, "ia": {"Iron Plate": "Placa de hierro", "Gear": "Engranaje"}}


class Repo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = validar.RAIZ
        self.addCleanup(lambda: setattr(validar, "RAIZ", raiz))
        self.dir = validar.RAIZ = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "prueba")
        self.git("config", "user.email", "prueba@example.com")
        self.git("config", "commit.gpgsign", "false")
        self.escribir("es_ar/ae2.json", BASE)
        self.escribir("herramientas/validar.py", "")
        self.guardar()
        self.git("checkout", "-q", "-b", "aporte")

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.dir, check=True, capture_output=True, text=True).stdout.strip()

    def escribir(self, ruta, datos):
        f = self.dir / ruta
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(datos if isinstance(datos, str) else json.dumps(datos, ensure_ascii=False), encoding="utf-8")

    def guardar(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        return self.git("rev-parse", "HEAD")
