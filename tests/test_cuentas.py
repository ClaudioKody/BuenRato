import os; os.environ["BUEN_RATO_OFFLINE"] = "1"
import os
import sys
import unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from buen_rato import db, servicio
import index


class FakeReq:
    """Simula Supabase: guarda llamadas y devuelve respuestas segun la URL."""
    def __init__(self): self.llamadas = []; self.lista = []; self.resenas = []
    def __call__(self, metodo, url, cuerpo, headers):
        self.llamadas.append((metodo, url, cuerpo, headers))
        if "/auth/v1/signup" in url: return 200, {"id": "u1"}                       # requiere confirmar correo
        if "/auth/v1/token" in url:
            if cuerpo["password"] != "clave123": raise db.ErrorDB(400, "invalid")
            return 200, {"access_token": "JWT"}
        if "/auth/v1/user" in url: return 200, {"id": "u1"}
        if "/auth/v1/logout" in url: return 204, None
        if "resumen_resenas" in url: return 200, [{"contenido_id": 1, "cantidad": 4, "promedio": "1.0"}]
        if "/rest/v1/mi_lista" in url and metodo == "GET": return 200, self.lista
        if "/rest/v1/resenas" in url and metodo == "GET": return 200, self.resenas
        if "/rest/v1/perfiles" in url and metodo == "GET": return 200, [{"id": "u1", "nombre": "Ana", "generos_favoritos": []}]
        return 200, [{}]


class Pruebas(unittest.TestCase):
    def setUp(self):
        os.environ.update(SUPABASE_URL="https://x.supabase.co", SUPABASE_ANON_KEY="anon")
        for k in ("TMDB_API_KEY", "OMDB_API_KEY", "GEMINI_API_KEY"): os.environ.pop(k, None)
        self.f = FakeReq(); servicio.base = lambda: db.Supabase(req=self.f)
        servicio._cache.update(cat=None, com=0)

    def test_sin_base_modo_demo(self):
        servicio.base = lambda: None
        self.assertEqual(index.despachar("POST", "login", {}, {})[0], 503)

    def test_registro_validaciones_y_confirmacion(self):
        self.assertEqual(index.despachar("POST", "registro", {}, {"correo": "mal", "contrasena": "clave123"})[0], 400)
        self.assertEqual(index.despachar("POST", "registro", {}, {"correo": "a@b.com", "contrasena": "123"})[0], 400)
        cod, r = index.despachar("POST", "registro", {}, {"nombre": "Ana", "correo": "a@b.com", "contrasena": "clave123"})
        self.assertEqual(cod, 200); self.assertIn("mensaje", r)

    def test_login(self):
        self.assertEqual(index.despachar("POST", "login", {}, {"correo": "a@b.com", "contrasena": "mala"})[0], 401)
        self.assertEqual(index.despachar("POST", "login", {}, {"correo": "a@b.com", "contrasena": "clave123"})[1]["token"], "JWT")

    def test_errores_de_supabase_se_explican(self):
        casos = [(db.ErrorDB(422, "User already registered", "user_already_exists"), "registro", 400, "ya está registrado"),
                 (db.ErrorDB(429, "email rate limit exceeded", "over_email_send_rate_limit"), "registro", 429, "Esperá"),
                 (db.ErrorDB(500, "Database error saving new user", "unexpected_failure"), "registro", 500, "schema.sql"),
                 (db.ErrorDB(400, "Email not confirmed", "email_not_confirmed"), "login", 401, "confirmar tu correo"),
                 (db.ErrorDB(400, "Invalid login credentials", "invalid_credentials"), "login", 401, "incorrectos"),
                 (db.ErrorDB(422, "Signups not allowed for this instance", "signup_disabled"), "registro", 403, "desactivado")]
        for err, ruta, cod, frag in casos:
            def falla(*a, _e=err): raise _e
            servicio.base = lambda f=falla: db.Supabase(req=f)
            c, r = index.despachar("POST", ruta, {}, {"correo": "a@b.com", "contrasena": "clave123", "nombre": "A"})
            self.assertEqual(c, cod, err.mensaje); self.assertIn(frag, r["error"])

    def test_diagnostico_no_expone_claves(self):
        def req(m, url, cuerpo, h):
            if "settings" in url: return 200, {"disable_signup": False, "mailer_autoconfirm": False, "external": {"email": True}}
            if "resenas" in url and "resumen" not in url: raise db.ErrorDB(404, "relation does not exist", "PGRST205")
            return 200, []
        servicio.base = lambda: db.Supabase(req=req)
        c, d = index.despachar("GET", "diagnostico", {}, {})
        self.assertTrue(d["confirmar_correo"]); self.assertEqual(d["perfiles"], "ok"); self.assertIn("404", d["resenas"])
        self.assertNotIn("anon", str(d)); self.assertNotIn("supabase.co", str(d))

    def test_rutas_privadas_exigen_token(self):
        for r in ("lista", "perfil"): self.assertEqual(index.despachar("GET", r, {}, {})[0], 401)
        self.assertEqual(index.despachar("POST", "resena", {}, {"contenido_id": 1, "puntuacion": 5})[0], 401)

    def test_lista_y_resenas_viajan_con_el_token_del_usuario(self):
        self.assertEqual(index.despachar("POST", "lista_agregar", {}, {"contenido_id": 1}, "JWT")[0], 200)
        m, url, cuerpo, h = self.f.llamadas[-1]
        self.assertIn("on_conflict=user_id,contenido_id", url); self.assertEqual(h["Authorization"], "Bearer JWT")
        self.assertNotIn("user_id", cuerpo)                       # el usuario lo fija la base (auth.uid())
        self.assertEqual(index.despachar("POST", "lista_estado", {}, {"contenido_id": 1, "estado": "raro"}, "JWT")[0], 400)
        self.assertEqual(index.despachar("POST", "resena", {}, {"contenido_id": 1, "puntuacion": 9}, "JWT")[0], 400)
        self.assertEqual(index.despachar("POST", "resena", {}, {"contenido_id": 999, "puntuacion": 5}, "JWT")[0], 404)
        self.assertEqual(index.despachar("POST", "resena", {}, {"contenido_id": 1, "puntuacion": 4, "comentario": "ok"}, "JWT")[0], 200)

    def test_lista_une_catalogo_y_resena(self):
        self.f.lista = [{"contenido_id": 2, "estado": "terminado"}]
        self.f.resenas = [{"contenido_id": 2, "puntuacion": 5, "comentario": "genial"}]
        cod, lista = index.despachar("GET", "lista", {}, {}, "JWT")
        self.assertEqual((cod, lista[0]["titulo"], lista[0]["resena"]["puntuacion"]), (200, "Parasitos", 5))

    def test_resenas_de_la_comunidad_bajan_el_puntaje(self):
        import buen_rato.catalogo as c
        base = c.catalogo_demo().por_id(1).puntaje_unificado
        self.assertLess(servicio.catalogo().por_id(1).puntaje_unificado, base)   # 4 resenas de 1 estrella

    def test_recomendacion_excluye_terminados_del_usuario(self):
        self.f.lista = [{"contenido_id": 3, "estado": "terminado"}]              # Totoro (86 min)
        cod, r = index.despachar("GET", "recomendar", {"tiempo": "1 a 2 horas"}, {}, "JWT")
        self.assertNotIn("Mi Vecino Totoro", [t["titulo"] for t in r])

    def test_clave_publishable_no_va_como_bearer(self):
        b = db.Supabase(url="https://x.supabase.co", anon="sb_publishable_abc", req=self.f)
        self.assertNotIn("Authorization", b._h())
        self.assertEqual(b._h("JWT")["Authorization"], "Bearer JWT")
        self.assertIn("Authorization", db.Supabase(url="https://x", anon="eyJ.legacy", req=self.f)._h())

    def test_chat_cae_a_ia_simulada_si_gemini_falla(self):
        os.environ["GEMINI_API_KEY"] = "mala"
        import buen_rato.apis as apis
        apis.IAGemini.responder = lambda *a, **k: (_ for _ in ()).throw(OSError("sin red"))
        cod, r = index.despachar("POST", "chat", {}, {"mensaje": "tengo 3 horas"})
        os.environ.pop("GEMINI_API_KEY")
        self.assertEqual(cod, 200); self.assertTrue(r["sugerencias"])

    def test_error_de_sesion_vencida(self):
        def vencida(*a): raise db.ErrorDB(401, "jwt expired")
        servicio.base = lambda: db.Supabase(req=vencida)
        self.assertEqual(index.despachar("GET", "perfil", {}, {}, "viejo")[0], 401)


if __name__ == "__main__":
    unittest.main()
