import unittest

from entrenamiento.clinica import particion
from entrenamiento.evaluar import evaluar_fotos


class Evaluacion(unittest.TestCase):
    def setUp(self):
        self.fichas = []
        self.mediciones = []
        for i in range(120):
            identidad = f"Sede-{i}"
            bajo = i % 2 == 0
            self.fichas.append(dict(id=identidad, centro="Sede", edad=34, sexo="M",
                                    hb=10 if bajo else 15, embarazo=None, altitud=None))
            self.mediciones.append(dict(id=identidad, motivos=[], features=[i % 2, .4, .2]))

    def test_resultado_auxiliar_nunca_habilita_web_y_prueba_no_influye_en_pesos(self):
        informe, web = evaluar_fotos(self.fichas, self.mediciones)
        self.assertFalse(web["habilitado"])
        self.assertNotIn("pesos", web)
        self.assertIsNone(informe["primaria"]["prueba"]["sobre_fotos_aceptadas"]["matriz"])
        self.assertEqual(informe["exploratoria"]["prueba"]["sobre_fotos_aceptadas"]["n"], 24)
        pesos = informe["exploratoria"]["parametros_modelo"]
        self.assertIn("pendiente", pesos)
        grupos = particion(f["id"] for f in self.fichas)
        for ficha in self.fichas:
            if grupos[ficha["id"]] == "prueba":
                ficha["hb"] = 25 - ficha["hb"]
        otro, otra_web = evaluar_fotos(self.fichas, self.mediciones)
        self.assertEqual(pesos, otro["exploratoria"]["parametros_modelo"])
        self.assertEqual(web, otra_web)
        self.assertNotEqual(informe["exploratoria"]["prueba"]["sobre_fotos_aceptadas"]["matriz"],
                            otro["exploratoria"]["prueba"]["sobre_fotos_aceptadas"]["matriz"])

    def test_positivo_rechazado_se_cuenta_aparte(self):
        grupos = particion(f["id"] for f in self.fichas)
        i = next(i for i, f in enumerate(self.fichas)
                 if grupos[f["id"]] == "prueba" and f["hb"] == 10)
        self.mediciones[i].update(motivos=["Revisa el enfoque."], features=None)
        informe, _ = evaluar_fotos(self.fichas, self.mediciones)
        prueba = informe["exploratoria"]["prueba"]
        self.assertEqual(prueba["sobre_fotos_aceptadas"]["n"], 23)
        self.assertEqual(prueba["positivos_rechazados_calidad"], 1)
        self.assertEqual(prueba["rechazadas_calidad"], 1)

    def test_motivo_clinico_depende_de_los_campos_ausentes(self):
        self.fichas[0]["sexo"] = "F"
        _, web = evaluar_fotos(self.fichas, self.mediciones)
        self.assertIn("altitud de residencia ni el estado de embarazo", web["motivo"])
        for ficha in self.fichas:
            ficha.update(altitud=70, embarazo=False, hb=14)
        _, web = evaluar_fotos(self.fichas, self.mediciones)
        self.assertFalse(web["habilitado"])
        self.assertNotIn("altitud", web["motivo"])

    def test_fotos_faltantes_o_duplicadas_impiden_publicar_metricas(self):
        with self.assertRaises(ValueError):
            evaluar_fotos(self.fichas, self.mediciones[:-1])
        with self.assertRaises(ValueError):
            evaluar_fotos(self.fichas, self.mediciones + [self.mediciones[0]])
