"""Pruebas del ranking: python3 -m unittest discover herramientas"""
import os
import unittest

import ranking
from repo_de_prueba import Repo

T = lambda n, p: {f"{p}{i}": "x" for i in range(n)}


class Ranking(Repo):
    def entra(self, ruta, ia, asunto, fecha="2026-12-01"):
        self.escribir(ruta, {"revisadas": {}, "ia": ia})
        self.git("add", "-A")
        os.environ["GIT_COMMITTER_DATE"] = fecha + "T12:00:00Z"
        self.addCleanup(os.environ.pop, "GIT_COMMITTER_DATE", None)
        self.git("commit", "-qm", asunto)

    def setUp(self):
        super().setUp()
        self.git("checkout", "-q", "main")

    def fila(self, filas, u):
        return next(((f["mods"], f["textos"]) for f in filas if f["u"] == u), None)

    def test_autor(self):
        self.assertEqual("Ana-1", ranking.autor("Aporte #14 de Ana-1: 5 traducciones nuevas", ""))
        self.assertEqual("Ana", ranking.autor("Merge pull request #8 from Ana/rama", ""))
        self.assertEqual("Ana", ranking.autor("Merge pull request #8 de Ana (es_es)", ""))
        self.assertEqual("luchomart", ranking.autor("Primeras", "87014410+luchomart@users.noreply.github.com"))
        self.assertEqual("", ranking.autor("Aporte #1 de <b>: x", "x@y.z"))

    def test_mods_textos_y_meses(self):
        self.entra("es_ar/a.json", T(3, "a"), "Aporte #1 de Ana: 3", "2026-11-05")
        self.entra("es_ar/a.json", {**T(3, "a"), **T(9, "b")}, "Aporte #2 de Beto: 9")  # 9 < 10: textos sí, mod no
        self.entra("es_ar/b.json", T(5, "a"), "Aporte #3 de Beto: 5")
        self.entra("es_ar/b.json", {**T(5, "a"), **T(10, "c")}, "Aporte #4 de Ana: 10")
        d = ranking.datos()
        self.assertEqual((2, 13), self.fila(d["historico"], "Ana"))
        self.assertEqual((1, 14), self.fila(d["historico"], "Beto"))
        self.assertEqual((1, 3), self.fila(d["meses"]["2026-11"], "Ana"))
        self.assertEqual((1, 10), self.fila(d["meses"]["2026-12"], "Ana"))
        self.assertEqual("Ana", d["historico"][0]["u"], "más mods gana aunque tenga menos textos")

    def test_corregir_no_cambia_el_dueno_y_deshacer_resta(self):
        self.entra("es_ar/a.json", T(3, "a"), "Aporte #1 de Ana: 3")
        self.entra("es_ar/a.json", {k: "corregido" for k in T(3, "a")}, "Aporte #2 de Beto: 3")
        self.assertIsNone(self.fila(ranking.datos()["historico"], "Beto"))
        self.git("rm", "-q", "es_ar/a.json")
        self.git("commit", "-qm", "deshacer")
        self.assertIsNone(self.fila(ranking.datos()["historico"], "Ana"))

    def test_el_mismo_mod_en_dos_paises(self):
        self.entra("es_ar/a.json", T(3, "a"), "Aporte #1 de Ana: 3")
        self.entra("es_mx/a.json", T(3, "a"), "Aporte #2 de Ana: 3")
        ana = ranking.datos()["historico"][0]
        self.assertEqual((2, 1), (ana["mods"], ana["distintos"]))

    def test_la_lista_de_cada_persona_coincide_con_su_fila(self):
        self.entra("es_ar/a.json", T(3, "a"), "Aporte #1 de Ana: 3", "2026-11-05")
        self.entra("es_ar/a.json", {**T(3, "a"), **T(12, "b")}, "Aporte #2 de Beto: 12")
        self.entra("es_ar/b.json", T(5, "a"), "Aporte #3 de Ana: 5")
        d = ranking.datos()
        self.assertEqual({"2026-11": ["Ana"], "2026-12": ["Beto"]}, d["archivos"][0][6])
        for mes, filas in d["meses"].items():
            for f in filas:
                self.assertEqual(f["mods"], sum(f["u"] in a[6].get(mes, []) for a in d["archivos"]), (mes, f))
        for f in d["historico"]:
            self.assertEqual(f["mods"], sum(f["u"] in a[5] for a in d["archivos"]), f)

    def test_quien_no_quiere_aparecer(self):
        self.escribir("herramientas/sin_ranking.txt", "# nota\nana\n")
        self.entra("es_ar/a.json", T(3, "a"), "Aporte #1 de Ana: 3")
        d = ranking.datos()
        self.assertNotIn("Ana", str(d))
        self.assertEqual(6, d["total"])


if __name__ == "__main__":
    unittest.main()
