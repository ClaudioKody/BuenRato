import os; os.environ["BUEN_RATO_OFFLINE"] = "1"
import json
import unittest
from buen_rato import apis
from buen_rato.catalogo import catalogo_demo
from buen_rato.recomendador import Recomendador, Asistente_IA
from buen_rato.usuario import Usuario


class PruebasAPIs(unittest.TestCase):
    def setUp(self):
        import os; os.environ.update(TMDB_API_KEY="k", OMDB_API_KEY="k", GEMINI_API_KEY="k")

    def test_tmdb_omdb_normalizan(self):
        f = apis.FuenteTMDB(get=lambda u, **k: {"vote_average": 8.4})
        self.assertEqual(f.normalizar_puntaje(f.consultar_api("movie/157336")), 84.0)
        o = apis.FuenteOMDb(get=lambda u, **k: {"imdbRating": "8.7"})
        self.assertEqual(o.consultar_api("tt0816692"), 8.7)
        with self.assertRaises(LookupError): apis.FuenteOMDb(get=lambda u, **k: {"Response": "False", "Error": "x"}).consultar_api("tt0")

    def test_libros_y_anilist(self):
        g = apis.FuenteGoogleBooks(get=lambda u, **k: {"items": [{"volumeInfo": {"averageRating": 4.5}}]})
        self.assertEqual(g.normalizar_puntaje(g.consultar_api("978")), 90.0)
        a = apis.FuenteAniList(post=lambda u, q, **k: {"data": {"Media": {"averageScore": 82}}})
        self.assertEqual(a.consultar_api(30013), 82.0)

    def test_gemini_no_puede_inventar_titulos(self):
        cat = catalogo_demo()
        resp = {"candidates": [{"content": {"parts": [{"text": json.dumps({"ids": [999, 2], "motivo": {"2": "buen suspenso"}})}]}}]}
        ia = Asistente_IA(Recomendador(cat), proveedor=apis.IAGemini(post=lambda *a, **k: resp))
        u = Usuario.registrarse(1, "A", "a@b.com", "clave123")
        r = ia.enviar_mensaje(u, "tengo 3 horas")
        self.assertEqual([t.titulo for t, _ in r["sugerencias"]], ["Parasitos"])

    def test_falta_clave(self):
        import os; del os.environ["TMDB_API_KEY"]
        with self.assertRaises(RuntimeError): apis.FuenteTMDB(get=lambda u, **k: {}).consultar_api("movie/1")


if __name__ == "__main__":
    unittest.main()
