"""Catalogo en vivo: TMDB (peliculas y series) y Open Library (libros y comics).
Los ids son ESTABLES (offset + id de la fuente) porque Mi Lista y las resenas los guardan en la base."""
import os, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from .contenido import Pelicula, Serie, Libro, Comic
from .puntajes import Puntaje_externo
from .catalogo import FUENTES

OFFSET = {"movie": 1_000_000_000, "tv": 1_100_000_000, "libro": 1_200_000_000, "comic": 1_300_000_000}
IMG = "https://image.tmdb.org/t/p/w342"
CAMPOS = "key,title,author_name,first_publish_year,cover_i,number_of_pages_median,ratings_average,ratings_count"
TEMAS_LIBROS = {"science fiction": "ciencia ficción", "fantasy": "fantasía", "mystery": "misterio",
                "romance": "romance", "history": "historia", "thriller": "suspenso"}
TEMAS_COMICS = {"graphic novels": "novela gráfica", "superheroes": "superhéroes", "manga": "manga"}


def _tmdb(get, ruta, **params):
    q = urllib.parse.urlencode({"api_key": os.environ["TMDB_API_KEY"], "language": "es-AR", **params})
    return get(f"https://api.themoviedb.org/3/{ruta}?{q}")


def _puntaje(c, fuente, valor, votos=0):
    f = FUENTES[fuente]
    c.puntajes_externos.append(Puntaje_externo(0, f, f.normalizar_puntaje(float(valor)), int(votos or 0)))


def _poster(d):
    return IMG + d["poster_path"] if d.get("poster_path") else ""


def pelicula_desde(d):
    gen = ((d.get("genres") or [{}])[0].get("name") or "sin género").lower()
    crew = (d.get("credits") or {}).get("crew") or []
    director = next((x.get("name", "") for x in crew if x.get("job") == "Director"), "")
    ids = {"TMDB": f"movie/{d['id']}"}
    if d.get("imdb_id"): ids["OMDb"] = d["imdb_id"]
    c = Pelicula(OFFSET["movie"] + d["id"], d.get("title") or d.get("original_title", ""),
                 int((d.get("release_date") or "0")[:4] or 0), gen, d.get("overview", ""),
                 ids_externos=ids, poster=_poster(d), director=director, duracion_min=d.get("runtime") or 110)
    if d.get("vote_average"): _puntaje(c, "TMDB", d["vote_average"], d.get("vote_count"))
    return c


def serie_desde(d):
    gen = ((d.get("genres") or [{}])[0].get("name") or "sin género").lower()
    runtime = (d.get("episode_run_time") or [None])[0] or (d.get("last_episode_to_air") or {}).get("runtime") or 45
    ids = {"TMDB": f"tv/{d['id']}"}
    imdb = (d.get("external_ids") or {}).get("imdb_id")
    if imdb: ids["OMDb"] = imdb
    c = Serie(OFFSET["tv"] + d["id"], d.get("name") or d.get("original_name", ""),
              int((d.get("first_air_date") or "0")[:4] or 0), gen, d.get("overview", ""),
              ids_externos=ids, poster=_poster(d), temporadas=d.get("number_of_seasons") or 1,
              episodios=d.get("number_of_episodes") or 10, duracion_episodio=runtime)
    if d.get("vote_average"): _puntaje(c, "TMDB", d["vote_average"], d.get("vote_count"))
    return c


def _detalle(get, tipo, id_tmdb):
    try:
        extra = "credits" if tipo == "movie" else "external_ids"
        d = _tmdb(get, f"{tipo}/{id_tmdb}", append_to_response=extra)
        return pelicula_desde(d) if tipo == "movie" else serie_desde(d)
    except Exception:
        return None


def _detalles(get, tipo, ids):
    with ThreadPoolExecutor(max_workers=10) as ex:
        return [c for c in ex.map(lambda i: _detalle(get, tipo, i), ids) if c]


def cargar_tmdb(get, cuantas=30):
    """Las mejor puntuadas de TMDB (peliculas y series), con duracion y poster."""
    out = []
    for tipo in ("movie", "tv"):
        ids = []
        try:
            for pag in (1, 2):
                ids += [r["id"] for r in _tmdb(get, f"{tipo}/top_rated", page=pag).get("results", [])]
        except Exception:
            continue
        out += _detalles(get, tipo, list(dict.fromkeys(ids))[:cuantas])
    return out


def buscar_tmdb(get, texto, max_por_tipo=6):
    out = []
    for tipo in ("movie", "tv"):
        try:
            ids = [r["id"] for r in _tmdb(get, f"search/{tipo}", query=texto).get("results", [])][:max_por_tipo]
        except Exception:
            continue
        out += _detalles(get, tipo, ids)
    return out


def detalle_por_id(get, id_contenido):
    """Recupera un titulo de TMDB a partir de su id estable (para Mi Lista de titulos fuera del top)."""
    for tipo in ("movie", "tv"):
        base = OFFSET[tipo]
        if base <= id_contenido < base + 100_000_000:
            return _detalle(get, tipo, id_contenido - base)
    return None


# ---------------- Open Library ----------------
def _obra(d, tipo, genero):
    key = d["key"].split("/")[-1]                       # 'OL45883W'
    num = int("".join(ch for ch in key if ch.isdigit()) or 0)
    autor = ", ".join((d.get("author_name") or [])[:2])
    paginas = d.get("number_of_pages_median")
    tapa = f"https://covers.openlibrary.org/b/id/{d['cover_i']}-M.jpg" if d.get("cover_i") else ""
    comun = dict(ids_externos={"OpenLibrary": key}, poster=tapa)
    anio = d.get("first_publish_year") or 0
    if tipo == "comic":
        c = Comic(OFFSET["comic"] + num, d.get("title", ""), anio, genero, "", guionista=autor, tomos=1,
                  paginas_tomo=paginas or 150, **comun)
    else:
        c = Libro(OFFSET["libro"] + num, d.get("title", ""), anio, genero, "", autor=autor,
                  paginas=paginas or 250, **comun)
    if d.get("ratings_average"): _puntaje(c, "OpenLibrary", d["ratings_average"], d.get("ratings_count"))
    return c


def _ol(get, **params):
    return get("https://openlibrary.org/search.json?" + urllib.parse.urlencode({**params, "fields": CAMPOS}))


def _por_tema(get, tema, genero, tipo, cuantos=8):
    try:
        docs = _ol(get, q=f'subject:"{tema}"', sort="rating", limit=25).get("docs", [])
    except Exception:
        return []
    docs = [d for d in docs if d.get("key") and d.get("title") and d.get("ratings_average") and (d.get("ratings_count") or 0) >= 3]
    return [_obra(d, tipo, genero) for d in docs[:cuantos]]


def cargar_openlibrary(get):
    tareas = [(t, g, "libro") for t, g in TEMAS_LIBROS.items()] + [(t, g, "comic") for t, g in TEMAS_COMICS.items()]
    with ThreadPoolExecutor(max_workers=9) as ex:
        res = ex.map(lambda a: _por_tema(get, *a), tareas)
    return [c for lote in res for c in lote]


def buscar_libros(get, texto, cuantos=6):
    try:
        docs = _ol(get, q=texto, limit=15).get("docs", [])
    except Exception:
        return []
    return [_obra(d, "libro", "libro") for d in docs if d.get("key") and d.get("title")][:cuantos]
