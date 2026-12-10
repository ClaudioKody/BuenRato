"""Cliente minimo de Supabase (Auth + PostgREST) con la biblioteca estandar.
Se usa SOLO la clave anonima: la seguridad la imponen las politicas RLS del esquema SQL,
con el token (JWT) de cada usuario."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request


class ErrorDB(Exception):
    def __init__(self, estado, mensaje, codigo=None):
        super().__init__(mensaje); self.estado, self.mensaje, self.codigo = estado, mensaje, codigo


def _http(metodo, url, cuerpo, headers, timeout=15):
    data = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(url, data=data, method=metodo, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(); return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b"{}")
        except ValueError: d = {}
        raise ErrorDB(e.code, d.get("msg") or d.get("message") or d.get("error_description") or "Error de base de datos",
                      d.get("error_code") or d.get("code")) from e


def configurada():
    return bool(os.environ.get("SUPABASE_URL") and _clave_publica())


def _clave_publica():
    """Acepta la clave nueva (sb_publishable_...) o la anterior 'anon'."""
    return os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY")


class Supabase:
    def __init__(self, url=None, anon=None, req=_http):
        self.url = (url or os.environ["SUPABASE_URL"]).rstrip("/")
        self.anon = anon or _clave_publica()
        self.req = req

    def _h(self, token=None):
        h = {"apikey": self.anon, "Content-Type": "application/json"}
        # La clave nueva no es un JWT: solo se envia como Bearer si es la 'anon' antigua o hay token de usuario.
        if token or self.anon.startswith("eyJ"):
            h["Authorization"] = f"Bearer {token or self.anon}"
        return h

    @staticmethod
    def _filtros(f):
        return "&".join(f"{k}=eq.{urllib.parse.quote(str(v))}" for k, v in (f or {}).items())

    # ---- Auth ----
    def registrar(self, correo, contrasena, nombre):
        return self.req("POST", f"{self.url}/auth/v1/signup", {"email": correo, "password": contrasena, "data": {"nombre": nombre}}, self._h())[1]

    def entrar(self, correo, contrasena):
        return self.req("POST", f"{self.url}/auth/v1/token?grant_type=password", {"email": correo, "password": contrasena}, self._h())[1]

    def salir(self, token):
        self.req("POST", f"{self.url}/auth/v1/logout", None, self._h(token))

    def usuario(self, token):
        return self.req("GET", f"{self.url}/auth/v1/user", None, self._h(token))[1]

    # ---- Tablas ----
    def leer(self, tabla, token=None, filtros=None, extra=""):
        q = "&".join(x for x in ["select=*", self._filtros(filtros), extra] if x)
        return self.req("GET", f"{self.url}/rest/v1/{tabla}?{q}", None, self._h(token))[1] or []

    def guardar(self, tabla, token, fila, conflicto):
        h = {**self._h(token), "Prefer": "resolution=merge-duplicates,return=representation"}
        return self.req("POST", f"{self.url}/rest/v1/{tabla}?on_conflict={conflicto}", fila, h)[1]

    def actualizar(self, tabla, token, filtros, datos):
        h = {**self._h(token), "Prefer": "return=representation"}
        return self.req("PATCH", f"{self.url}/rest/v1/{tabla}?{self._filtros(filtros)}", datos, h)[1]

    def borrar(self, tabla, token, filtros):
        self.req("DELETE", f"{self.url}/rest/v1/{tabla}?{self._filtros(filtros)}", None, self._h(token))

    # ---- Diagnostico (solo lectura, sin secretos) ----
    def ajustes_auth(self):
        return self.req("GET", f"{self.url}/auth/v1/settings", None, self._h())[1] or {}

    def tabla_ok(self, tabla):
        """None si la tabla/vista responde; texto del problema si no existe o no hay permiso."""
        try:
            self.req("GET", f"{self.url}/rest/v1/{tabla}?select=*&limit=1", None, self._h()); return None
        except ErrorDB as e:
            return f"{e.estado} {e.codigo or ''} {e.mensaje}".strip()
