"""Pruebas del robot de los aportes, con un repo de git de mentira: python3 -m unittest discover herramientas"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import revisar_aportes as R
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

    def aporte(self, ia, ruta="es_ar/ae2.json", base=True):
        self.escribir(ruta, {"revisadas": BASE["revisadas"] if base else {}, "ia": {**(BASE["ia"] if base else {}), **ia}})
        return R.revisar("main", self.guardar())

    def frenado(self, r, texto):
        self.assertTrue(any(texto in m for m, _ in r.motivos), r.motivos)

    def test_solo_agregar_pasa(self):
        r = self.aporte({"Copper Wire": "Cable de cobre"})
        self.assertEqual([], r.motivos)
        self.assertEqual({"es_ar/ae2.json": {"Copper Wire": ("ia", "Cable de cobre")}}, r.nuevos)

    def test_cambiar_borrar_o_pasar_a_revisada_frena(self):
        self.frenado(self.aporte({"Gear": "Otra cosa"}), "Cambia 1")
        self.escribir("es_ar/ae2.json", {"revisadas": {"Drive": "Unidad", "Gear": "Engranaje"}, "ia": {"Iron Plate": "Placa de hierro"}})
        self.frenado(R.revisar("main", self.guardar()), "Cambia 1")
        self.escribir("es_ar/ae2.json", {"revisadas": {}, "ia": BASE["ia"]})
        self.frenado(R.revisar("main", self.guardar()), "Borra 1")
        self.git("rm", "-q", "es_ar/ae2.json")
        self.frenado(R.revisar("main", self.guardar()), "Borra 1")

    def test_tocar_otra_cosa_frena_aunque_despues_se_deshaga(self):
        self.escribir("herramientas/validar.py", "malo")
        self.frenado(self.aporte({"A": "B"}), "no son traducciones")
        self.escribir("herramientas/validar.py", "")
        self.frenado(self.aporte({"A": "B", "C": "D"}), "no son traducciones")

    def test_rutas_raras_y_enlaces_simbolicos_frenan(self):
        self.frenado(self.aporte({"A": "B"}, "es_ar/sub/x.json", base=False), "no son traducciones")
        self.frenado(self.aporte({"A": "B"}, "es_zz/x.json", base=False), "no son traducciones")
        self.git("reset", "-q", "--hard", "main")
        (self.dir / "es_ar/link.json").symlink_to("/etc/passwd")
        self.frenado(R.revisar("main", self.guardar()), "mal formados")

    def test_json_roto_frena(self):
        for malo in ("{", "[]", '{"ia": {"a": 1}}', '{"ia": {"a": ""}}', '{"otra": {}}', '{"ia": {"a": "b", "a": "c"}}',
                     '{"ia": {"a": "\\ud800"}}', "[" * 100_000):
            self.escribir("es_ar/nuevo.json", malo)
            self.frenado(R.revisar("main", self.guardar()), "mal formados")

    def test_textos_sospechosos_frenan(self):
        for en, es, motivo in (("Hi", "Entrá a discord.gg/abc", "links"), ("Hi", "Mirá https://malo.com", "links"),
                               ("See https://a.com/x", "Mirá https://a.com/y", "links"), ("Hi", "sos un pelotudo", "insultos"),
                               ("Hi", '{"clickEvent": 1}', "acciones"), ("%s items", "objetos", "marcadores")):
            self.frenado(self.aporte({en: es}), motivo)

    def test_sin_falsas_alarmas(self):
        r = self.aporte({"Shub Niggurath Familiar": "Familiar Shub Niggurath", "Go to https://a.com/x/ now": "Andá a https://a.com/x.",
                         "to $(l:https://p.com)p.com/$$(li)You": "a $(l:https://p.com)p.com/$. $(li)Vos", "Ender Lead": "Rienda de ender",
                         "Wither effect": "Efecto de descomposición"})
        self.assertEqual([], r.motivos)
        self.assertEqual({}, r.descartados)
        self.assertEqual(5, r.total)

    def test_errores_conocidos_se_sacan_y_el_resto_entra(self):
        r = self.aporte({"Molten Lead": "Soga fundida", "Sulfur Ore": "Mena de azufre", "Kill the Wither": "Mata al Descomposición",
                         "Anima": "\x1b[32mAnima", "Copper Wire": "Cable de cobre"})
        self.assertEqual([], r.motivos)
        self.assertEqual(["Copper Wire"], list(r.nuevos["es_ar/ae2.json"]))
        self.assertEqual(4, len(r.descartados))
        self.assertIsNone(R.descarta("es_es", "Sulfur Ore", "Mena de azufre"), "en es_es la palabra oficial es mena")

    def test_mucho_texto_en_ingles_frena(self):
        ingles = {f"The machine number {i} works with the power of steam": f"The machine number {i} works with the power of vapor" for i in range(30)}
        self.frenado(self.aporte(ingles), "Demasiados textos con errores")

    def test_dos_aportes_que_chocan_se_unen(self):
        sha = self.git("rev-parse", "HEAD")
        self.escribir("es_ar/ae2.json", {"revisadas": BASE["revisadas"], "ia": {**BASE["ia"], "Wire": "Cable", "Belt": "Cinta"}})
        sha = self.guardar()
        self.git("checkout", "-q", "main")
        self.escribir("es_ar/ae2.json", {"revisadas": BASE["revisadas"], "ia": {**BASE["ia"], "Wire": "Alambre"}})
        self.guardar()
        r = R.revisar("main", sha)
        self.assertEqual([], r.motivos)
        self.assertEqual(1, r.ya_estaban)
        R.aceptar(sha, r, 7, "alguien")
        datos = json.loads((self.dir / "es_ar/ae2.json").read_text(encoding="utf-8"))
        self.assertEqual({**BASE["ia"], "Wire": "Alambre", "Belt": "Cinta"}, datos["ia"])
        self.assertEqual(BASE["revisadas"], datos["revisadas"])
        self.assertIn(sha, self.git("log", "-1", "--format=%P"), "el aporte queda como padre: GitHub lo da por aceptado")
        self.assertEqual(validar.indice(), json.loads((self.dir / "index.json").read_text(encoding="utf-8")))
        self.assertEqual("", self.git("status", "--porcelain"))
        self.frenado(R.revisar("main", sha), "No suma nada nuevo")

    def test_lo_ajeno_se_muestra_sin_links_ni_menciones(self):
        t = R.comentario(self.aporte({"Hi": "`` @alguien https://malo.com\n# título"}), False)
        self.assertNotIn("\n# título", t)
        self.assertIn("`es_ar/ae2.json: malo.com`", t)
        self.assertEqual("`a @b c`", R.codigo("a `@b`\nc"))


if __name__ == "__main__":
    unittest.main()
