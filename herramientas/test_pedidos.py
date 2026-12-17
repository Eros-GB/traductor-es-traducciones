"""Pruebas de los pedidos: python3 -m unittest discover herramientas"""
import unittest

import pedidos

HAY = {("farmersdelight", "es_ar"): 120, ("create", "es_mx"): 1}


def issue(n, mod, pais="Argentina", link="_No response_"):
    return {"number": n, "body": f"### Mod\r\n\r\n{mod}\r\n\r\n### Link del mod\r\n\r\n{link}\r\n\r\n### Español de\r\n\r\n{pais}\r\n\r\n### Versión de Minecraft\r\n\r\n_No response_"}


class Pedidos(unittest.TestCase):
    def decide(self, *issues):
        return [(n, motivo) for n, _, motivo in pedidos.decidir(list(issues), HAY)]

    def test_cierra_el_que_ya_esta_en_ese_pais(self):
        self.assertEqual([(1, "completed")], self.decide(issue(1, "Farmer's Delight")))
        self.assertEqual([], self.decide(issue(1, "Farmer's Delight", "Chile")))
        self.assertEqual([], self.decide(issue(1, "Create Addition", "México")), "el nombre tiene que ser el mismo, no parecido")

    def test_reconoce_el_link(self):
        for l in ("https://modrinth.com/mod/farmers-delight", "https://www.curseforge.com/minecraft/mc-mods/farmers-delight/files"):
            self.assertEqual([(1, "completed")], self.decide(issue(1, "el de cocina", link=l)))

    def test_repetidos_van_al_primero(self):
        self.assertEqual([(5, "not_planned")], self.decide(issue(3, "Otro Mod"), issue(4, "Otro Mod", "Chile"), issue(5, "otro-mod")))

    def test_lo_que_no_se_entiende_queda_para_una_persona(self):
        self.assertEqual([], self.decide({"number": 1, "body": None}, {"number": 2, "body": "hola"}, issue(3, "??"), issue(4, "Create", "Perú")))


if __name__ == "__main__":
    unittest.main()
