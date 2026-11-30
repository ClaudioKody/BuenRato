"""Catalogo en vivo: TMDB (peliculas y series) y Open Library (libros y comics).
Los ids son ESTABLES (offset + id de la fuente) porque Mi Lista y las resenas los guardan en la base."""
import os, urllib.parse, zlib
from concurrent.futures import ThreadPoolExecutor
from .contenido import Pelicula, Serie, Libro, Comic
from .puntajes import Puntaje_externo
from .catalogo import FUENTES

OFFSET = {"movie": 1_000_000_000, "tv": 1_100_000_000, "libro": 1_200_000_000, "comic": 1_300_000_000}
IMG = "https://image.tmdb.org/t/p/w342"
CAMPOS = "key,title,author_name,first_publish_year,cover_i,number_of_pages_median,ratings_average,ratings_count"
# (consulta de Open Library, genero, formato)
TEMAS_OL = [(f'subject:"{t}"', g, "libro") for t, g in {
    "science fiction": "ciencia ficción", "fantasy": "fantasía", "mystery": "misterio", "romance": "romance",
    "history": "historia", "thriller": "suspenso", "horror": "terror", "adventure": "aventura",
    "biography": "biografía", "humor": "comedia", "young adult fiction": "juvenil", "philosophy": "filosofía",
    "classic literature": "clásicos"}.items()] + [
    ('language:spa subject:fiction', "literatura en español", "libro"),
    ('language:spa subject:novela', "literatura en español", "libro")] + [
    (f'subject:"{t}"', g, "comic") for t, g in {
    "graphic novels": "novela gráfica", "superheroes": "superhéroes", "manga": "manga",
    "comic books": "cómic", "webcomics": "cómic"}.items()]
# generos de TMDB para ampliar el abanico (id de genero)
GENEROS_MOVIE = [35, 27, 16, 28, 10749, 18, 878, 12, 53, 80, 14, 99, 9648]
GENEROS_TV = [35, 18, 16, 80, 10765, 9648, 10759, 99]


def _tmdb(get, ruta, **params):
    q = urllib.parse.urlencode({"api_key": os.environ["TMDB_API_KEY"], "language": "es-AR", **params})
    return get(f"https://api.themoviedb.org/3/{ruta}?{q}")


def _puntaje(c, fuente, valor, votos=0):
    f = FUENTES[fuente]
    c.puntajes_externos.append(Puntaje_externo(0, f, f.normalizar_puntaje(float(valor)), int(votos or 0)))


def _poster(d):
    return IMG + d["poster_path"] if d.get("poster_path") else ""


def _generos(d):
    nombres = [str(g.get("name", "")).lower() for g in (d.get("genres") or []) if g.get("name")]
    return (nombres[0] if nombres else "sin género"), nombres[1:4]


def pelicula_desde(d):
    gen, extra = _generos(d)
    crew = (d.get("credits") or {}).get("crew") or []
    director = next((x.get("name", "") for x in crew if x.get("job") == "Director"), "")
    ids = {"TMDB": f"movie/{d['id']}"}
    if d.get("imdb_id"): ids["OMDb"] = d["imdb_id"]
    c = Pelicula(OFFSET["movie"] + d["id"], d.get("title") or d.get("original_title", ""),
                 int((d.get("release_date") or "0")[:4] or 0), gen, d.get("overview", ""),
                 ids_externos=ids, poster=_poster(d), generos_extra=extra, director=director, duracion_min=d.get("runtime") or 110)
    if d.get("vote_average"): _puntaje(c, "TMDB", d["vote_average"], d.get("vote_count"))
    return c


def serie_desde(d):
    gen, extra = _generos(d)
    runtime = (d.get("episode_run_time") or [None])[0] or (d.get("last_episode_to_air") or {}).get("runtime") or 45
    ids = {"TMDB": f"tv/{d['id']}"}
    imdb = (d.get("external_ids") or {}).get("imdb_id")
    if imdb: ids["OMDb"] = imdb
    c = Serie(OFFSET["tv"] + d["id"], d.get("name") or d.get("original_name", ""),
              int((d.get("first_air_date") or "0")[:4] or 0), gen, d.get("overview", ""),
              ids_externos=ids, poster=_poster(d), generos_extra=extra, temporadas=d.get("number_of_seasons") or 1,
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


def cargar_tmdb(get, destino=None):
    """Abanico amplio de TMDB: las mejor puntuadas, las mejores por genero y las mejores en espanol.
    Cada titulo se agrega a `destino` apenas llega (asi se puede usar lo que alcance a cargar)."""
    destino = destino if destino is not None else []
    tareas = []
    for tipo, generos, minimo in (("movie", GENEROS_MOVIE, 1500), ("tv", GENEROS_TV, 400)):
        tareas += [(tipo, f"{tipo}/top_rated", {"page": p}, 20) for p in (1, 2, 3)]
        tareas += [(tipo, f"discover/{tipo}", {"with_genres": g, "sort_by": "vote_average.desc", "vote_count.gte": minimo}, 8) for g in generos]
        tareas.append((tipo, f"discover/{tipo}", {"with_original_language": "es", "sort_by": "vote_average.desc", "vote_count.gte": 300}, 14))

    def listar(t):
        try: return t[0], [r["id"] for r in _tmdb(get, t[1], **t[2]).get("results", [])][:t[3]]
        except Exception: return t[0], []

    def uno(job):
        c = _detalle(get, *job)
        if c: destino.append(c)

    with ThreadPoolExecutor(max_workers=16) as ex:
        vistos, trabajos = set(), []
        for tipo, ids in ex.map(listar, tareas):
            for i in ids:
                if (tipo, i) not in vistos: vistos.add((tipo, i)); trabajos.append((tipo, i))
        list(ex.map(uno, trabajos))
    return destino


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


def _por_tema(get, consulta, genero, tipo, cuantos=10):
    try:
        docs = _ol(get, q=consulta, sort="rating", limit=30).get("docs", [])
    except Exception:
        return []
    docs = [d for d in docs if d.get("key") and d.get("title") and d.get("ratings_average") and (d.get("ratings_count") or 0) >= 3]
    return [_obra(d, tipo, genero) for d in docs[:cuantos]]


def cargar_openlibrary(get, destino=None):
    destino = destino if destino is not None else []

    def tema(a):
        destino.extend(_por_tema(get, *a))

    with ThreadPoolExecutor(max_workers=10) as ex:
        list(ex.map(tema, TEMAS_OL))
    return destino


def buscar_libros(get, texto, cuantos=6):
    try:
        docs = _ol(get, q=texto, limit=15).get("docs", [])
    except Exception:
        return []
    return [_obra(d, "libro", "libro") for d in docs if d.get("key") and d.get("title")][:cuantos]


# ---------------- Google Books (comics e historietas) ----------------
CONSULTAS_COMICS = [
    ('subject:"Comics & Graphic Novels" superheroes', "superhéroes"),
    ('subject:"Comics & Graphic Novels" manga', "manga"),
    ('subject:"Comics & Graphic Novels" fantasy', "fantasía"),
    ('subject:"Comics & Graphic Novels" science fiction', "ciencia ficción"),
    ('subject:"Comics & Graphic Novels" crime', "crimen"),
    ('subject:"Comics & Graphic Novels" autobiography', "biografía"),
    ('subject:"Comics & Graphic Novels"', "novela gráfica"),
    ('historieta argentina', "historieta"),
    ('inauthor:Quino Mafalda', "humor"),
    ('inauthor:Liniers Macanudo', "humor"),
    ('inauthor:Oesterheld', "historieta"),
]


def _volumen(d, genero):
    v = d.get("volumeInfo") or {}
    if not d.get("id") or not v.get("title"): return None
    ide = 1_300_000_000 + zlib.crc32(d["id"].encode()) % 90_000_000     # estable para el mismo volumen
    anio = int((v.get("publishedDate") or "0")[:4] or 0) if (v.get("publishedDate") or "0")[:4].isdigit() else 0
    tapa = (v.get("imageLinks") or {}).get("thumbnail", "").replace("http://", "https://")
    c = Comic(ide, v["title"], anio, genero, (v.get("description") or "")[:600], ids_externos={"GoogleBooks": d["id"]}, poster=tapa,
              guionista=", ".join((v.get("authors") or [])[:2]), tomos=1, paginas_tomo=v.get("pageCount") or 120)
    if v.get("averageRating"): _puntaje(c, "GoogleBooks", v["averageRating"], v.get("ratingsCount"))
    return c


def cargar_googlebooks(get, destino=None):
    destino = destino if destino is not None else []
    clave = os.environ.get("GOOGLE_BOOKS_API_KEY")

    def consulta(a):
        q, genero = a
        params = {"q": q, "maxResults": 20, "printType": "books", "orderBy": "relevance"}
        if clave: params["key"] = clave
        try:
            items = get("https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(params)).get("items", [])
        except Exception:
            return
        # se prefieren los que tienen puntaje; se completan con algunos sin puntaje para dar variedad
        cs = [c for c in (_volumen(i, genero) for i in items) if c]
        con = [c for c in cs if c.puntajes_externos]
        sin = [c for c in cs if not c.puntajes_externos]
        destino.extend(con[:8] + sin[:max(0, 6 - len(con))])

    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(consulta, CONSULTAS_COMICS))
    return destino
