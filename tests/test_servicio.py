import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from buen_rato import apis
from buen_rato.catalogo import catalogo_demo
import index


class PruebasServicio(unittest.TestCase):
    def test_actualizar_puntajes_con_apis(self):
        os.environ.update(TMDB_API_KEY="k")
        c = catalogo_demo()
        r = c.actualizar_puntajes({"TMDB": apis.FuenteTMDB(get=lambda u, **k: {"vote_average": 10})})
        self.assertEqual(r["ok"], 5)
        self.assertEqual(c.por_id(1).puntajes_externos[0].valor_normalizado, 100.0)

    def test_si_la_api_falla_se_conserva_el_puntaje(self):
        def falla(u, **k): raise OSError("sin red")
        c = catalogo_demo(); antes = c.por_id(1).puntaje_unificado
        r = c.actualizar_puntajes({"TMDB": apis.FuenteTMDB(get=falla)})
        self.assertEqual(r["ok"], 0); self.assertEqual(c.por_id(1).puntaje_unificado, antes)

    def test_rutas(self):
        for k in ("TMDB_API_KEY", "OMDB_API_KEY"): os.environ.pop(k, None)
        index.servicio._cache.update(cat=None, com=0)
        self.assertEqual(index.despachar("GET", "titulo", {"id": "999"}, {})[0], 404)
        self.assertEqual(index.despachar("POST", "chat", {}, {"mensaje": ""})[0], 400)
        cod, datos = index.despachar("GET", "catalogo", {"tipo": "serie"}, {})
        self.assertTrue(cod == 200 and all(d["tipo"] == "serie" for d in datos))


if __name__ == "__main__":
    unittest.main()


class PruebaWSGI(unittest.TestCase):
    def llamar(self, metodo, ruta, query="", cuerpo=b""):
        import io
        out = {}
        env = {"REQUEST_METHOD": metodo, "PATH_INFO": ruta, "QUERY_STRING": query, "CONTENT_LENGTH": str(len(cuerpo)),
               "wsgi.input": io.BytesIO(cuerpo)}
        res = index.app(env, lambda st, h: out.update(st=st, h=dict(h)))
        import json; return out["st"], json.loads(b"".join(res))

    def test_app_wsgi_responde_json(self):
        for k in ("TMDB_API_KEY", "OMDB_API_KEY"): os.environ.pop(k, None)
        index.servicio._cache.update(cat=None, com=0)
        self.assertTrue(callable(index.app))
        st, d = self.llamar("GET", "/api/index", "accion=catalogo&tipo=libro")
        self.assertEqual(st, "200 OK"); self.assertTrue(all(x["tipo"] == "libro" for x in d))
        st, d = self.llamar("GET", "/api/top", "")
        self.assertEqual(st, "200 OK")
        st, d = self.llamar("POST", "/api/chat", "", b'{"mensaje":"tengo 3 horas"}')
        self.assertEqual(st, "200 OK"); self.assertIn("aviso", d)
        self.assertEqual(self.llamar("GET", "/api/nada")[0], "404 Not Found")
