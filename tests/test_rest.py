import io
import json
import os
import sys
import unittest

os.environ["BUEN_RATO_OFFLINE"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import index
from buen_rato import db, rest, servicio
from tests.test_cuentas import FakeReq


def llamar(metodo, ruta, cuerpo=None, token=None):
    """Hace un pedido HTTP completo a la aplicacion WSGI. Devuelve (estado, datos, cabeceras)."""
    ruta, _, consulta = ruta.partition("?")
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else b""
    env = {"REQUEST_METHOD": metodo, "PATH_INFO": ruta, "QUERY_STRING": consulta, "CONTENT_LENGTH": str(len(datos)),
           "wsgi.input": io.BytesIO(datos)}
    if token: env["HTTP_AUTHORIZATION"] = "Bearer " + token
    salida = {}
    cuerpo_resp = b"".join(index.app(env, lambda estado, cab: salida.update(estado=estado, cab=dict(cab))))
    return int(salida["estado"][:3]), (json.loads(cuerpo_resp) if cuerpo_resp else None), salida["cab"]


class PruebasTraduccion(unittest.TestCase):
    def test_recursos_y_verbos(self):
        casos = [("GET", ["titulos"], "catalogo"), ("GET", ["titulos", "7"], "titulo"), ("GET", ["titulos", "7", "similares"], "similares"),
                 ("PUT", ["titulos", "7", "resena"], "resena"), ("DELETE", ["titulos", "7", "resena"], "resena_eliminar"),
                 ("POST", ["lista"], "lista_agregar"), ("PATCH", ["lista", "7"], "lista_estado"), ("DELETE", ["lista", "7"], "lista_quitar"),
                 ("POST", ["usuarios"], "registro"), ("GET", ["usuarios", "me"], "perfil"), ("PATCH", ["usuarios", "me"], "preferencias"),
                 ("POST", ["sesiones"], "login"), ("DELETE", ["sesiones"], "logout"), ("GET", ["recomendaciones"], "recomendar"),
                 ("GET", ["recomendaciones", "sorpresa"], "sorprendeme"), ("POST", ["asistente", "mensajes"], "chat")]
        for metodo, partes, esperada in casos:
            t = rest.traducir(metodo, partes, {}, {})
            self.assertEqual(t.ruta, esperada, (metodo, partes))

    def test_el_id_de_la_url_llega_al_cuerpo_y_a_la_consulta(self):
        t = rest.traducir("DELETE", ["lista", "42"], {}, {})
        self.assertEqual((t.cuerpo["contenido_id"], t.exito), (42, 204))
        self.assertEqual(rest.traducir("GET", ["titulos", "42"], {}, {}).q["id"], "42")

    def test_errores(self):
        self.assertEqual(rest.traducir("DELETE", ["titulos"], {}, {})[0], 405)
        self.assertEqual(rest.traducir("GET", ["titulos", "abc"], {}, {})[0], 404)
        self.assertEqual(rest.traducir("GET", ["lista", "1"], {}, {})[0], 405)
        self.assertEqual(rest.traducir("GET", ["usuarios", "otro"], {}, {})[0], 404)
        self.assertIsNone(rest.traducir("GET", ["estado"], {}, {}))          # ruta antigua: no es REST


class PruebasHTTP(unittest.TestCase):
    def setUp(self):
        os.environ.update(SUPABASE_URL="https://x.supabase.co", SUPABASE_ANON_KEY="anon")
        self.f = FakeReq(); servicio.base = lambda: db.Supabase(req=self.f)
        servicio._cache.update(cat=None, com=0)

    def test_lectura_de_titulos(self):
        cod, d, cab = llamar("GET", "/api/titulos?limite=3&orden=titulo")
        self.assertEqual((cod, len(d["items"])), (200, 3)); self.assertIn("s-maxage", cab["Cache-Control"])
        self.assertEqual(llamar("GET", "/api/titulos/1")[1]["id"], 1)
        self.assertEqual(llamar("GET", "/api/titulos/999999")[0], 404)
        self.assertEqual(llamar("GET", "/api/titulos/1/similares")[0], 200)

    def test_codigos_http_de_escritura(self):
        cod, d, _ = llamar("POST", "/api/sesiones", {"correo": "a@b.com", "contrasena": "clave123"})
        self.assertEqual((cod, d["token"]), (201, "JWT"))
        self.assertEqual(llamar("POST", "/api/lista", {"contenido_id": 1}, "JWT")[0], 201)
        self.assertEqual(llamar("PATCH", "/api/lista/1", {"estado": "terminado"}, "JWT")[0], 200)
        cod, d, _ = llamar("DELETE", "/api/lista/1", token="JWT")
        self.assertEqual((cod, d), (204, None))
        self.assertEqual(llamar("PUT", "/api/titulos/1/resena", {"puntuacion": 5, "comentario": "Muy buena"}, "JWT")[0], 200)
        self.assertEqual(llamar("PUT", "/api/titulos/1/resena", {"puntuacion": 9}, "JWT")[0], 400)
        self.assertEqual(llamar("DELETE", "/api/titulos/1/resena", token="JWT")[0], 204)
        self.assertEqual(llamar("GET", "/api/usuarios/me", token="JWT")[0], 200)
        self.assertEqual(llamar("DELETE", "/api/sesiones", token="JWT")[0], 204)

    def test_sin_sesion_y_metodo_incorrecto(self):
        self.assertEqual(llamar("DELETE", "/api/lista/1")[0], 401)
        self.assertEqual(llamar("PUT", "/api/titulos")[0], 405)

    def test_rutas_antiguas_siguen_funcionando(self):
        self.assertEqual(llamar("GET", "/api/estado")[0], 200)
        self.assertEqual(llamar("GET", "/api/catalogo?limite=2")[1]["total"] >= 10, True)
        self.assertEqual(llamar("POST", "/api/login", {"correo": "a@b.com", "contrasena": "clave123"})[1]["token"], "JWT")


if __name__ == "__main__":
    unittest.main()


class PruebasSeguridad(unittest.TestCase):
    ESPERADAS = ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy", "Permissions-Policy")

    def test_cabeceras_en_la_api(self):
        _, _, cab = llamar("GET", "/api/titulos?limite=1")
        for h in self.ESPERADAS:
            self.assertIn(h, cab)

    def test_cabeceras_en_la_pagina(self):
        env = {"REQUEST_METHOD": "GET", "PATH_INFO": "/", "QUERY_STRING": "", "wsgi.input": io.BytesIO(b"")}
        salida = {}
        b"".join(index.app(env, lambda e, c: salida.update(cab=dict(c))))
        for h in self.ESPERADAS:
            self.assertIn(h, salida["cab"])

    def test_el_reintento_no_arma_javascript_con_texto_del_usuario(self):
        html = open(os.path.join(os.path.dirname(__file__), "..", "public", "index.html"), encoding="utf-8").read()
        self.assertNotIn("enviar(\\''+esc(m)", html)
        self.assertIn("enviar(ULTIMO)", html)

    def test_no_hay_claves_en_el_codigo(self):
        import re
        raiz = os.path.join(os.path.dirname(__file__), "..")
        patron = re.compile(r"AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}")
        for carpeta, _, archivos in os.walk(raiz):
            if ".git" in carpeta.split(os.sep) or "__pycache__" in carpeta:
                continue
            for a in archivos:
                if a.endswith((".py", ".html", ".md", ".sql", ".toml", ".yml", ".example", ".json", ".webmanifest")):
                    with open(os.path.join(carpeta, a), encoding="utf-8", errors="ignore") as f:
                        self.assertIsNone(patron.search(f.read()), f"posible clave en {a}")
