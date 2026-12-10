import os; os.environ["BUEN_RATO_OFFLINE"] = "1"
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
        self.assertTrue(cod == 200 and all(d["tipo"] == "serie" for d in datos["items"]))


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
        self.assertEqual(st, "200 OK"); self.assertTrue(all(x["tipo"] == "libro" for x in d["items"]))
        st, d = self.llamar("GET", "/api/top", "")
        self.assertEqual(st, "200 OK")
        st, d = self.llamar("POST", "/api/chat", "", b'{"mensaje":"tengo 3 horas"}')
        self.assertEqual(st, "200 OK"); self.assertIn("aviso", d)
        self.assertEqual(self.llamar("GET", "/api/nada")[0], "404 Not Found")


class PruebasEnVivo(unittest.TestCase):
    """Catalogo en vivo con respuestas simuladas de TMDB y Open Library (sin red)."""
    def get(self, url, **k):
        if "top_rated" in url: return {"results": [{"id": 603, "vote_average": 8.2, "vote_count": 25000}, {"id": 604, "vote_average": 8.0, "vote_count": 900}]}
        if "/movie/603" in url:
            return {"id": 603, "title": "Matrix", "release_date": "1999-03-30", "genres": [{"name": "Ciencia ficción"}], "runtime": 136,
                    "vote_average": 8.2, "vote_count": 25000, "poster_path": "/m.jpg", "imdb_id": "tt0133093",
                    "credits": {"crew": [{"job": "Director", "name": "Lana Wachowski"}]}}
        if "/movie/604" in url: raise OSError("falla una")
        if "/tv/" in url or "top_rated" in url: return {"results": []}
        if "openlibrary" in url:
            return {"docs": [{"key": "/works/OL45883W", "title": "Dune", "author_name": ["F. Herbert"], "first_publish_year": 1965,
                              "cover_i": 123, "number_of_pages_median": 600, "ratings_average": 4.3, "ratings_count": 900},
                             {"key": "/works/OL1W", "title": "Sin puntaje"}]}
        return {}

    def test_peliculas_y_libros_en_vivo(self):
        from buen_rato import fuentes_vivas as v
        os.environ["TMDB_API_KEY"] = "k"
        pelis = v.cargar_tmdb(self.get)
        self.assertEqual([p.titulo for p in pelis], ["Matrix"])                 # la que falla se ignora
        m = pelis[0]
        self.assertEqual((m.id_contenido, m.estimar_tiempo(), m.director), (1_000_000_603, 136, "Lana Wachowski"))
        self.assertEqual(m.ids_externos["OMDb"], "tt0133093"); self.assertTrue(m.poster.endswith("/m.jpg"))
        self.assertAlmostEqual(m.puntaje_unificado, 82.0)
        libros = v.cargar_openlibrary(self.get)
        self.assertTrue(libros and all(80 < l.puntaje_unificado < 90 for l in libros))   # solo con puntaje
        self.assertTrue(libros[0].id_contenido >= 1_200_000_000)
        self.assertEqual(v.detalle_por_id(self.get, 1_000_000_603).titulo, "Matrix")   # recuperar por id estable

    def test_catalogo_sin_duplicados_y_generos(self):
        from buen_rato import fuentes_vivas as v
        from buen_rato.catalogo import catalogo_demo
        c = catalogo_demo(); os.environ["TMDB_API_KEY"] = "k"
        for t in v.cargar_tmdb(self.get): c.agregar_item(t)
        self.assertFalse(c.agregar_item(v.cargar_tmdb(self.get)[0]))
        self.assertTrue(any(g["valor"] == "ciencia ficcion" and g["cantidad"] >= 3 for g in c.generos()))


class PruebasAsistente(unittest.TestCase):
    def setUp(self):
        from buen_rato.catalogo import catalogo_demo
        from buen_rato.recomendador import Recomendador, Asistente_IA
        self.ia = Asistente_IA(Recomendador(catalogo_demo()))

    def test_no_repite_lo_ya_sugerido_y_ofrece_chips(self):
        r1 = self.ia.enviar_mensaje(None, "tengo 3 horas")
        ids1 = [t.id_contenido for t, _ in r1["sugerencias"]]
        r2 = self.ia.enviar_mensaje(None, "otra opción", [{"rol": "asistente", "texto": "", "ids": ids1}])
        ids2 = [t.id_contenido for t, _ in r2["sugerencias"]]
        self.assertTrue(ids1 and ids2 and not set(ids1) & set(ids2))
        self.assertTrue(2 <= len(r2["chips"]) <= 5)

    def test_pedido_sin_tiempo_no_filtra_por_duracion(self):
        cands, ctx = self.ia.construir_contexto(None, "quiero algo de ciencia ficción")
        self.assertIsNone(ctx["minutos"]); self.assertEqual(ctx["genero"], "ciencia ficcion")
        self.assertTrue(any(c.estimar_tiempo() > 180 for c in cands))       # entran series y libros largos

    def test_relaja_filtros_en_vez_de_rendirse(self):
        cands, ctx = self.ia.construir_contexto(None, "una película de 10 minutos de terror")
        self.assertTrue(cands and ctx["relajado"])

    def test_saludo_no_recomienda(self):
        r = self.ia.enviar_mensaje(None, "hola")
        self.assertEqual(r["sugerencias"], []); self.assertTrue(r["texto"])


class PruebaGoogleBooks(unittest.TestCase):
    def test_comics_desde_google_books(self):
        from buen_rato import fuentes_vivas as v
        def get(url, **k):
            return {"items": [{"id": "abc123", "volumeInfo": {"title": "Maus", "authors": ["A. Spiegelman"], "publishedDate": "1991-01-01",
                                "pageCount": 296, "averageRating": 4.5, "ratingsCount": 40, "imageLinks": {"thumbnail": "http://x/y.jpg"}}},
                               {"id": "zzz", "volumeInfo": {"title": "Sin puntaje"}}, {"volumeInfo": {"title": "sin id"}}]}
        r = v.cargar_googlebooks(get)
        m = next(c for c in r if c.titulo == "Maus")
        self.assertEqual((m.tipo, m.puntaje_unificado, m.poster), ("comic", 84.5, "https://x/y.jpg"))
        self.assertEqual(m.id_contenido, v.cargar_googlebooks(get)[0].id_contenido)      # id estable entre cargas
        self.assertTrue(1_300_000_000 <= m.id_contenido < 1_400_000_000)


class PruebasNuevas(unittest.TestCase):
    def setUp(self):
        os.environ["BUEN_RATO_OFFLINE"] = "1"
        for k in ("TMDB_API_KEY", "OMDB_API_KEY"): os.environ.pop(k, None)
        index.servicio._cache.update(cat=None, com=0)

    def test_serie_un_capitulo_por_dia(self):
        from buen_rato.contenido import Serie
        s = Serie(1, "X", 2020, "drama", episodios=26, duracion_episodio=55, temporadas=3)
        self.assertTrue(s.cabe_en(60)); self.assertFalse(s.cabe_en(30))
        self.assertEqual(s.plan(60)["dias"], 26); self.assertIsNone(s.plan(30))
        corta = Serie(2, "Y", 2020, "comedia", episodios=10, duracion_episodio=22)
        p = corta.plan(30)
        self.assertEqual((p["por_dia"], p["dias"]), (1, 10))
        self.assertEqual(corta.plan(60)["por_dia"], 2)
        self.assertIn("cap", corta.to_dict(minutos=30)["plan"]["texto"])
        self.assertNotIn("plan", corta.to_dict())

    def test_cupos_mil_neto(self):
        from buen_rato.catalogo import catalogo_demo, TOTAL_MAX
        from buen_rato.contenido import Pelicula
        c = catalogo_demo()
        for i in range(2000): c.agregar_item(Pelicula(5000 + i, f"P{i}", 2000, "drama", duracion_min=100))
        self.assertLessEqual(len(c.titulos), TOTAL_MAX)
        self.assertTrue(c.agregar_item(Pelicula(99999, "Buscada", 2000, "drama"), forzar=True))

    def test_inicio_similares_y_paginado(self):
        cod, d = index.despachar("GET", "inicio", {}, {})
        self.assertEqual(cod, 200); self.assertTrue(d["estantes"])
        cod, r = index.despachar("GET", "catalogo", {"limite": "3", "orden": "titulo"}, {})
        self.assertEqual(len(r["items"]), 3); self.assertGreaterEqual(r["total"], 10)
        cod, sim = index.despachar("GET", "similares", {"id": "1"}, {})
        self.assertEqual(cod, 200); self.assertTrue(all(x["id"] != 1 for x in sim))

    def test_chat_media_hora_series(self):
        cod, r = index.despachar("POST", "chat", {}, {"mensaje": "tengo media hora, una serie de suspenso"})
        self.assertEqual((cod, r["minutos"]), (200, 30))
        for s in r["sugerencias"]:      # si la serie entra de a un capitulo, trae su plan diario
            if s["tipo"] == "serie" and s["id"] == 4: self.assertNotIn("plan", s)   # Dark: 55 min > 30


class PruebasPlataformas(unittest.TestCase):
    def test_donde_ver_y_filtro(self):
        from buen_rato import fuentes_vivas as v
        from buen_rato.catalogo import catalogo_demo
        d = {"id": 9, "title": "Peli", "release_date": "2020-01-01", "genres": [{"name": "Drama"}], "runtime": 100, "vote_average": 8,
             "watch/providers": {"results": {"AR": {"link": "https://x", "flatrate": [{"provider_name": "Netflix", "logo_path": "/n.png"}],
                                                    "rent": [{"provider_name": "Apple TV"}]}}}}
        p = v.pelicula_desde(d)
        self.assertEqual(p.plataformas, ["Netflix"]); self.assertEqual(p.to_dict()["plat"], ["Netflix"])
        self.assertTrue(p.to_dict(True)["donde"]["rent"])
        c = catalogo_demo(); c.agregar_item(p)
        self.assertEqual([t.titulo for t in c.buscar(plataforma="netflix")], ["Peli"])
        self.assertEqual(c.plataformas()[0]["nombre"], "Netflix")
        sin = v.pelicula_desde({"id": 10, "title": "Otra", "genres": []})
        self.assertIsNone(sin.donde); self.assertNotIn("plat", sin.to_dict())


class PruebasResolver(unittest.TestCase):
    """Cada instancia del servidor tiene su propio catalogo: una ficha debe abrirse aunque el titulo no este cargado."""
    def setUp(self):
        os.environ.pop("BUEN_RATO_OFFLINE", None)
        os.environ["TMDB_API_KEY"] = "x"
        index.servicio._cache.update(cat=None, com=0)
        self._sr = index.servicio.sin_red; index.servicio.sin_red = lambda: False
        self._cat = index.servicio.catalogo
        from buen_rato.catalogo import catalogo_demo
        c = catalogo_demo(); index.servicio.catalogo = lambda: c

    def tearDown(self):
        index.servicio.sin_red = self._sr; index.servicio.catalogo = self._cat
        os.environ["BUEN_RATO_OFFLINE"] = "1"; os.environ.pop("TMDB_API_KEY", None)

    def _get(self, url):
        if "openlibrary.org" in url:
            if "key%3A" in url and "OL45883W" not in url: return {"docs": []}      # esa obra no existe
            return {"docs": [{"key": "/works/OL45883W", "title": "Dune", "author_name": ["Frank Herbert"], "first_publish_year": 1965,
                              "number_of_pages_median": 400, "ratings_average": 4.3, "ratings_count": 900}]}
        if "googleapis" in url:
            return {"items": [{"id": "abcDEF", "volumeInfo": {"title": "Maus", "authors": ["Spiegelman"], "pageCount": 296,
                                                              "averageRating": 5, "ratingsCount": 1}}]}
        if "/movie/" in url:
            return {"id": 603, "title": "Matrix", "release_date": "1999-03-30", "genres": [{"name": "Acción"}], "runtime": 136, "vote_average": 8.2}
        return {}

    def test_recupera_cada_formato(self):
        from buen_rato import apis, fuentes_vivas as v
        apis.http_get = self._get
        lib = index.servicio.resolver(1_200_000_000 + 45883)
        self.assertEqual((lib.titulo, lib.tipo), ("Dune", "libro"))
        mov = index.servicio.resolver(1_000_000_000 + 603)
        self.assertEqual(mov.titulo, "Matrix")
        gid = 1_300_000_000 + __import__("zlib").crc32(b"abcDEF") % 90_000_000
        com = index.servicio.resolver(gid, "Maus")
        self.assertEqual((com.titulo, com.tipo), ("Maus", "comic"))
        self.assertIsNone(index.servicio.resolver(gid, None))           # sin titulo no hay forma de hallarlo
        cod, _ = index.despachar("GET", "titulo", {"id": str(gid), "t": "Maus"}, {})
        self.assertEqual(cod, 200)

    def test_pocos_votos_no_dan_100(self):
        from buen_rato import fuentes_vivas as v
        c = v._volumen({"id": "z", "volumeInfo": {"title": "Uno", "averageRating": 5, "ratingsCount": 1}}, "cómic")
        self.assertLess(c.puntaje_unificado, 80)
