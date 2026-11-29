"""Clientes de las APIs externas. Las claves se leen de variables de entorno (nunca en el codigo).
http_get se puede reemplazar (pruebas sin red)."""
import json, os, urllib.parse, urllib.request
from .puntajes import Fuente_puntaje

USER_AGENT = "BuenRato/0.1 (" + os.environ.get("BUEN_RATO_CONTACTO", "contacto@example.org") + ")"


def http_get(url, headers=None, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def http_post(url, cuerpo, headers=None, timeout=30):
    req = urllib.request.Request(url, data=json.dumps(cuerpo).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _clave(nombre):
    v = os.environ.get(nombre)
    if not v:
        raise RuntimeError(f"Falta la variable de entorno {nombre} (ver .env.example)")
    return v


class FuenteTMDB(Fuente_puntaje):
    """Peliculas y series. id_externo = 'movie/603' o 'tv/1399'. Escala 0-10."""
    def __init__(self, get=http_get):
        super().__init__(1, "TMDB", 1.0, "https://api.themoviedb.org/3", 10); self.get = get

    def consultar_api(self, id_externo):
        d = self.get(f"{self.url_api}/{id_externo}?api_key={_clave('TMDB_API_KEY')}&language=es-AR")
        return float(d["vote_average"])

    def buscar(self, texto, tipo="movie"):
        d = self.get(f"{self.url_api}/search/{tipo}?api_key={_clave('TMDB_API_KEY')}&language=es-AR&query={urllib.parse.quote(texto)}")
        return [{"id_externo": f"{tipo}/{r['id']}", "titulo": r.get("title") or r.get("name"),
                 "anio": int((r.get("release_date") or r.get("first_air_date") or "0")[:4] or 0),
                 "sinopsis": r.get("overview", "")} for r in d.get("results", [])]


class FuenteOMDb(Fuente_puntaje):
    """Puntaje de IMDb (y Rotten Tomatoes / Metacritic en el JSON). id_externo = 'tt0816692'. Escala 0-10."""
    def __init__(self, get=http_get):
        super().__init__(2, "OMDb (IMDb)", 1.2, "https://www.omdbapi.com/", 10); self.get = get

    def consultar_api(self, id_externo):
        d = self.get(f"{self.url_api}?apikey={_clave('OMDB_API_KEY')}&i={id_externo}")
        if d.get("Response") == "False" or d.get("imdbRating") in (None, "N/A"):
            raise LookupError(d.get("Error", "Sin puntaje"))
        return float(d["imdbRating"])


class FuenteGoogleBooks(Fuente_puntaje):
    """Libros. id_externo = ISBN o id de volumen. Escala 0-5."""
    def __init__(self, get=http_get):
        super().__init__(3, "Google Books", 1.0, "https://www.googleapis.com/books/v1", 5); self.get = get

    def consultar_api(self, id_externo):
        clave = os.environ.get("GOOGLE_BOOKS_API_KEY")
        suf = f"&key={clave}" if clave else ""
        d = self.get(f"{self.url_api}/volumes?q=isbn:{id_externo}{suf}")
        for it in d.get("items", []):
            r = it.get("volumeInfo", {}).get("averageRating")
            if r is not None: return float(r)
        raise LookupError("Sin puntaje para ese libro")


class FuenteOpenLibrary(Fuente_puntaje):
    """Libros (datos abiertos, sin clave). id_externo = 'OL45883W' (work). Escala 0-5."""
    def __init__(self, get=http_get):
        super().__init__(4, "Open Library", 1.0, "https://openlibrary.org", 5); self.get = get

    def consultar_api(self, id_externo):
        d = self.get(f"{self.url_api}/works/{id_externo}/ratings.json")
        prom = d.get("summary", {}).get("average")
        if prom is None: raise LookupError("Sin puntaje")
        return float(prom)


class FuenteAniList(Fuente_puntaje):
    """Manga/anime (GraphQL, sin clave). id_externo = id numerico. Escala 0-100."""
    def __init__(self, post=http_post):
        super().__init__(5, "AniList", 1.0, "https://graphql.anilist.co", 100); self.post = post

    def consultar_api(self, id_externo):
        q = {"query": "query($id:Int){Media(id:$id){averageScore}}", "variables": {"id": int(id_externo)}}
        d = self.post(self.url_api, q)
        v = d["data"]["Media"]["averageScore"]
        if v is None: raise LookupError("Sin puntaje")
        return float(v)


# ---------------- IA ----------------
from .recomendador import ProveedorIA


class IAGemini(ProveedorIA):
    """Gemini via Google AI Studio (plan gratuito). El modelo es configurable por GEMINI_MODEL."""
    def __init__(self, post=http_post):
        self.post = post
        self.modelo = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

    def responder(self, mensaje, candidatos):
        lista = "\n".join(f"{c.id_contenido}: {c.titulo} ({c.tipo}, {c.estimar_tiempo()} min, {c.puntaje_unificado}/100)"
                          for c in candidatos)
        prompt = ("Sos el asistente de la app Buen Rato. Elegi hasta 3 titulos SOLO de esta lista, "
                  "segun el pedido del usuario, y explica en una frase por que.\n"
                  f"Lista:\n{lista}\n\nPedido: {mensaje}\n"
                  'Responde solo JSON: {"ids":[...],"motivo":{"<id>":"<frase>"}}')
        d = self.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.modelo}:generateContent",
                      {"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"responseMimeType": "application/json"}},
                      headers={"x-goog-api-key": _clave("GEMINI_API_KEY")})
        r = json.loads(d["candidates"][0]["content"]["parts"][0]["text"])
        return {"ids": [int(i) for i in r.get("ids", [])],
                "motivo": {int(k): v for k, v in r.get("motivo", {}).items()}}
