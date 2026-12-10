"""Clientes de las APIs externas. Las claves se leen de variables de entorno (nunca en el codigo).
http_get se puede reemplazar (pruebas sin red)."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from .recomendador import ProveedorIA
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


class IAGemini(ProveedorIA):
    """Gemini via Google AI Studio (plan gratuito). Usa GEMINI_MODEL; si ese modelo no existe,
    busca solo uno 'flash' vigente en la lista de modelos de la cuenta."""
    URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, post=http_post, get=http_get):
        self.post, self.get = post, get
        self.modelo = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

    def _descubrir_modelo(self):
        d = self.get(f"{self.URL}/models?pageSize=100", headers={"x-goog-api-key": _clave("GEMINI_API_KEY")})
        malos = ("lite", "image", "tts", "live", "audio", "thinking", "exp", "embedding", "robotics", "computer")
        nombres = [m["name"].split("/")[-1] for m in d.get("models", [])
                   if "generateContent" in m.get("supportedGenerationMethods", [])
                   and "flash" in m["name"] and not any(x in m["name"] for x in malos)]
        if not nombres: raise LookupError("No hay modelos flash disponibles")
        return sorted(nombres, reverse=True)[0]

    def _llamar(self, prompt):
        return self.post(f"{self.URL}/models/{self.modelo}:generateContent",
                         {"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9}},
                         headers={"x-goog-api-key": _clave("GEMINI_API_KEY")})

    def responder(self, mensaje, candidatos, historial=None, contexto=None):
        lista = "\n".join(f"{c.id_contenido}|{c.titulo}|{c.anio}|{c.tipo}|{'/'.join(c.todos_generos[:2])}|{f'cap:{c.duracion_episodio}min|{c.episodios}cap' if c.tipo == 'serie' else str(c.estimar_tiempo()) + 'min'}|{c.puntaje_unificado}"
                          for c in candidatos[:110])
        previo = "\n".join(f"{h.get('rol', 'usuario')}: {str(h.get('texto', ''))[:300]}" for h in (historial or [])[-10:])
        ctx = contexto or {}
        pista = []
        if ctx.get("minutos"): pista.append(f"El usuario dispone de unos {ctx['minutos']} minutos.")
        if ctx.get("relajado"): pista.append("No hubo candidatos que cumplan exactamente el pedido: aclaralo con naturalidad y ofrece lo mas cercano.")
        prompt = (
            "Sos el asistente de Buen Rato, una app que recomienda peliculas, series, libros y comics para el tiempo libre. "
            "Hablas en espanol rioplatense, con calidez y naturalidad, como un amigo que sabe mucho (maximo 3 frases).\n"
            "REGLAS:\n"
            "- Recomenda SOLO titulos de la lista de candidatos (formato id|titulo|anio|formato|generos|duracion|puntaje 0-100; en las series la duracion es de UN capitulo y cuantos capitulos tiene). Nunca inventes titulos ni ids.\n"
            "- Hasta 3 recomendaciones por respuesta; si el pedido es abierto, varia los formatos. Explica en una frase por que cada una encaja.\n"
            "- Entende pedidos libres: estado de animo ('algo para llorar'), compania ('para ver en pareja'), tiempo, genero, 'parecido a X', 'otra', 'mas corto', 'mas actual'. "
            "Si pide algo parecido a un titulo que no esta, decilo y ofrece lo mas cercano de la lista.\n"
            "- SERIES POR CAPITULO: si el usuario tiene poco tiempo (media hora, 20 minutos...) podes proponer una serie para ver UN capitulo por dia; decile cuanto dura cada capitulo y en cuantos dias la termina.\n"
            "- Si el usuario solo conversa, saluda o agradece, respondele con simpatia y proponele que te cuente que tiene ganas de ver o leer (sin recomendar).\n"
            "- Si el pedido es ambiguo, hace UNA pregunta corta y ofrece igual 1 o 2 opciones.\n"
            "- 'chips': 3 a 5 respuestas cortas (maximo 4 palabras) que el usuario podria tocar para seguir, coherentes con lo que acabas de decir.\n"
            + " ".join(pista) + f"\n\nCandidatos:\n{lista or '(ninguno)'}\n\nConversacion previa:\n{previo or '(ninguna)'}\n\n"
            f"Mensaje actual del usuario: {mensaje}\n\n"
            'Responde SOLO JSON: {"respuesta":"...","ids":[...],"motivo":{"<id>":"<frase>"},"chips":["..."]}')
        try:
            d = self._llamar(prompt)
        except urllib.error.HTTPError as e:
            if e.code != 404: raise
            self.modelo = self._descubrir_modelo(); d = self._llamar(prompt)
        except Exception as e:
            if getattr(e, "estado", None) != 404: raise
            self.modelo = self._descubrir_modelo(); d = self._llamar(prompt)
        r = json.loads(d["candidates"][0]["content"]["parts"][0]["text"])
        return {"respuesta": str(r.get("respuesta", ""))[:600], "ids": [int(i) for i in r.get("ids", [])],
                "motivo": {int(k): str(v)[:200] for k, v in (r.get("motivo") or {}).items()},
                "chips": [str(c) for c in (r.get("chips") or [])][:5]}
