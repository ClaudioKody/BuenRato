"""Catalogo en vivo: TMDB (peliculas y series) y Open Library (libros y comics).
Los ids son ESTABLES (offset + id de la fuente) porque Mi Lista y las resenas los guardan en la base."""
import os
import time
import urllib.parse
import zlib
from concurrent.futures import ThreadPoolExecutor
from .contenido import norm, Pelicula, Serie, Libro, Comic
from .puntajes import Puntaje_externo
from .catalogo import FUENTES

OFFSET = {"movie": 1_000_000_000, "tv": 1_100_000_000, "libro": 1_200_000_000, "comic": 1_300_000_000}
IMG = "https://image.tmdb.org/t/p/w342"
LOGO = "https://image.tmdb.org/t/p/w92"


def region():
    """Pais para las plataformas (BUEN_RATO_REGION, por defecto Argentina)."""
    return os.environ.get("BUEN_RATO_REGION", "AR").upper()
CAMPOS = "key,title,author_name,first_publish_year,cover_i,number_of_pages_median,ratings_average,ratings_count"
# (consulta de Open Library, genero, formato)
LIBROS_TEMAS = {
    "science fiction": "ciencia ficción", "fantasy": "fantasía", "mystery": "misterio", "romance": "romance",
    "history": "historia", "thriller": "suspenso", "horror": "terror", "adventure": "aventura",
    "biography": "biografía", "humor": "comedia", "young adult fiction": "juvenil", "philosophy": "filosofía",
    "classic literature": "clásicos", "psychology": "psicología", "poetry": "poesía", "short stories": "cuentos",
    "dystopia": "distopía", "crime": "policial", "war": "bélica", "science": "divulgación científica",
    "self-help": "crecimiento personal", "travel": "viajes", "business": "negocios", "mythology": "mitología",
    "detective and mystery stories": "policial", "magic realism": "realismo mágico", "love stories": "romance",
    "space opera": "ciencia ficción", "political fiction": "ficción política", "essays": "ensayo"}
TEMAS_OL = [(f'subject:"{t}"', g, "libro") for t, g in LIBROS_TEMAS.items()] + [
    ('language:spa subject:fiction', "literatura en español", "libro"),
    ('language:spa subject:novela', "literatura en español", "libro"),
    ('language:spa subject:cuentos', "literatura en español", "libro"),
    ('language:spa subject:poesia', "literatura en español", "libro")] + [
    (f'subject:"{t}"', g, "comic") for t, g in {
    "graphic novels": "novela gráfica", "superheroes": "superhéroes", "manga": "manga",
    "comic books": "cómic", "webcomics": "cómic"}.items()]
# generos de TMDB para ampliar el abanico (id de genero)
GENEROS_MOVIE = [35, 27, 16, 28, 10749, 18, 878, 12, 53, 80, 14, 99, 9648]
GENEROS_TV = [35, 18, 16, 80, 10765, 9648, 10759, 99, 10768, 10762, 37]
OBJETIVO = {"movie": 800, "tv": 580}     # candidatos a pedir (algo mas que el cupo, por si alguno falla)
IDIOMAS = ["es", "fr", "it", "ja", "ko", "de", "pt"]


def _tmdb(get, ruta, **params):
    q = urllib.parse.urlencode({"api_key": os.environ["TMDB_API_KEY"], "language": "es-AR", **params})
    url = f"https://api.themoviedb.org/3/{ruta}?{q}"
    try:
        return get(url)
    except Exception:
        time.sleep(0.4)          # un reintento: TMDB a veces corta por limite de velocidad
        return get(url)


def _puntaje(c, fuente, valor, votos=0):
    """Agrega el puntaje normalizado. Con pocos votos se acerca al promedio (70), asi un 5/5 de un solo
    voto no figura como 100: la confianza crece con la cantidad de votos."""
    f = FUENTES[fuente]
    v, n = f.normalizar_puntaje(float(valor)), int(votos or 0)
    if fuente != "TMDB":
        v = round((n * v + 15 * 70) / (n + 15), 1)
    c.puntajes_externos.append(Puntaje_externo(0, f, v, n))


def _poster(d):
    return IMG + d["poster_path"] if d.get("poster_path") else ""


def _generos(d):
    nombres = [str(g.get("name", "")).lower() for g in (d.get("genres") or []) if g.get("name")]
    return (nombres[0] if nombres else "sin género"), nombres[1:4]


def _donde(d):
    """Plataformas donde verlo en la region (datos de JustWatch via TMDB)."""
    r = ((d.get("watch/providers") or {}).get("results") or {}).get(region())
    if not r: return None
    def lista(k):
        vistos, out = set(), []
        for x in r.get(k) or []:
            n = x.get("provider_name")
            if n and n not in vistos:
                vistos.add(n); out.append({"n": n, "logo": LOGO + x["logo_path"] if x.get("logo_path") else ""})
        return out
    out = {"region": region(), "link": r.get("link", ""), "flatrate": lista("flatrate"), "free": lista("free") + lista("ads"),
           "rent": lista("rent"), "buy": lista("buy")}
    return out if any(out[k] for k in ("flatrate", "free", "rent", "buy")) else None


def pelicula_desde(d):
    gen, extra = _generos(d)
    crew = (d.get("credits") or {}).get("crew") or []
    director = next((x.get("name", "") for x in crew if x.get("job") == "Director"), "")
    ids = {"TMDB": f"movie/{d['id']}"}
    if d.get("imdb_id"): ids["OMDb"] = d["imdb_id"]
    c = Pelicula(OFFSET["movie"] + d["id"], d.get("title") or d.get("original_title", ""),
                 int((d.get("release_date") or "0")[:4] or 0), gen, d.get("overview", ""),
                 ids_externos=ids, poster=_poster(d), generos_extra=extra, director=director, duracion_min=d.get("runtime") or 110, donde=_donde(d))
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
              episodios=d.get("number_of_episodes") or 10, duracion_episodio=runtime, donde=_donde(d))
    if d.get("vote_average"): _puntaje(c, "TMDB", d["vote_average"], d.get("vote_count"))
    return c


def _detalle(get, tipo, id_tmdb):
    try:
        extra = ("credits" if tipo == "movie" else "external_ids") + ",watch/providers"
        d = _tmdb(get, f"{tipo}/{id_tmdb}", append_to_response=extra)
        return pelicula_desde(d) if tipo == "movie" else serie_desde(d)
    except Exception:
        return None


def _detalles(get, tipo, ids):
    with ThreadPoolExecutor(max_workers=10) as ex:
        return [c for c in ex.map(lambda i: _detalle(get, tipo, i), ids) if c]


def cargar_tmdb(get, destino=None):
    """Abanico amplio de TMDB: mejor puntuadas, mejores por genero, por idioma y populares.
    Se eligen las mejores candidatas por formato y cada titulo se agrega a `destino` apenas llega."""
    destino = destino if destino is not None else []
    tareas = []
    for tipo, generos, minimo, tops, pgs in (("movie", GENEROS_MOVIE, 600, 20, 6), ("tv", GENEROS_TV, 250, 14, 5)):
        tareas += [(tipo, f"{tipo}/top_rated", {"page": p}) for p in range(1, tops + 1)]
        tareas += [(tipo, f"{tipo}/popular", {"page": p}) for p in (1, 2, 3)]
        tareas += [(tipo, f"discover/{tipo}", {"with_genres": g, "sort_by": "vote_average.desc", "vote_count.gte": minimo, "page": p})
                   for g in generos for p in range(1, pgs + 1)]
        tareas += [(tipo, f"discover/{tipo}", {"with_original_language": i, "sort_by": "vote_average.desc", "vote_count.gte": 200, "page": p})
                   for i in IDIOMAS for p in (1, 2, 3, 4)]

    def listar(t):
        try:
            return t[0], [(r["id"], r.get("vote_average") or 0, r.get("vote_count") or 0) for r in _tmdb(get, t[1], **t[2]).get("results", [])]
        except Exception:
            return t[0], []

    def uno(job):
        c = _detalle(get, *job)
        if c: destino.append(c)

    with ThreadPoolExecutor(max_workers=20) as ex:
        por_tipo = {"movie": {}, "tv": {}}
        for tipo, filas in ex.map(listar, tareas):
            for i, va, vc in filas:
                if vc >= 150: por_tipo[tipo][i] = va
        trabajos = []
        for tipo, d in por_tipo.items():
            mejores = sorted(d, key=lambda i: -d[i])[:OBJETIVO[tipo]]
            trabajos += [(tipo, i) for i in mejores]
        # se intercalan peliculas y series para que ambas lleguen aunque se corte el tiempo
        trabajos.sort(key=lambda j: (-por_tipo[j[0]][j[1]] // 1, j[1]))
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


def libro_por_id(get, id_contenido, titulo=None):
    """Recupera un libro/comic (Open Library o Google Books) por su id estable, o por su titulo si se conoce."""
    for tipo, genero in (("libro", "libro"), ("comic", "comic")):
        base = OFFSET[tipo]
        if base <= id_contenido < base + 100_000_000:
            try:
                docs = _ol(get, q=f"key:/works/OL{id_contenido - base}W", limit=1).get("docs", [])
                if docs and docs[0].get("title") and (not titulo or norm(docs[0]["title"]) == norm(titulo)):
                    return _obra(docs[0], tipo, genero)      # con titulo conocido se verifica que sea la misma obra
            except Exception:
                pass
    if titulo:                                           # Google Books: el id sale del hash del volumen, se busca por titulo
        try:
            q = urllib.parse.urlencode({"q": f'intitle:"{titulo}"', "maxResults": 20, "printType": "books"})
            for it in get("https://www.googleapis.com/books/v1/volumes?" + q).get("items", []):
                c = _volumen(it, "cómic")
                if c and c.id_contenido == id_contenido: return c
        except Exception:
            pass
        for d in buscar_libros(get, titulo, cuantos=15):
            if d.id_contenido == id_contenido: return d
    return None


# ---------------- Open Library ----------------
def _obra(d, tipo, genero):
    key = d["key"].split("/")[-1]                       # 'OL45883W'
    num = int("".join(ch for ch in key if ch.isdigit()) or 0)
    autor = ", ".join((d.get("author_name") or [])[:2])
    paginas = d.get("number_of_pages_median")
    tapa = f"https://covers.openlibrary.org/b/id/{d['cover_i']}-M.jpg" if d.get("cover_i") else ""
    comun = dict(ids_externos={"OpenLibrary": key}, poster=tapa, enlace=f"https://openlibrary.org/works/{key}")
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


def _por_tema(get, consulta, genero, tipo, cuantos=30):
    try:
        docs = _ol(get, q=consulta, sort="rating", limit=60).get("docs", [])
    except Exception:
        return []
    docs = [d for d in docs if d.get("key") and d.get("title") and d.get("ratings_average") and (d.get("ratings_count") or 0) >= 3]
    return [_obra(d, tipo, genero) for d in docs[:cuantos]]


def cargar_openlibrary(get, destino=None):
    destino = destino if destino is not None else []

    def tema(a):
        destino.extend(_por_tema(get, *a))

    with ThreadPoolExecutor(max_workers=12) as ex:
        list(ex.map(tema, TEMAS_OL))
    return destino


def buscar_libros(get, texto, cuantos=6):
    try:
        docs = _ol(get, q=texto, limit=15).get("docs", [])
    except Exception:
        return []
    return [_obra(d, "libro", "libro") for d in docs if d.get("key") and d.get("title")][:cuantos]


# ---------------- Google Books (comics e historietas) ----------------
_CG = 'subject:"Comics & Graphic Novels"'
CONSULTAS_COMICS = [(f'{_CG} {t}', g) for t, g in {
    "superheroes": "superhéroes", "manga": "manga", "fantasy": "fantasía", "science fiction": "ciencia ficción",
    "crime": "crimen", "autobiography": "biografía", "horror": "terror", "humor": "humor", "history": "historia",
    "romance": "romance", "adventure": "aventura", "dystopian": "distopía", "war": "bélica", "classics": "clásicos",
    "Batman": "superhéroes", "Spider-Man": "superhéroes", "shonen": "manga", "slice of life": "cotidiano",
    "detective": "policial", "animals": "infantil"}.items()] + [
    (_CG, "novela gráfica"),
    ('historieta argentina', "historieta"),
    ('inauthor:Quino Mafalda', "humor"),
    ('inauthor:Liniers Macanudo', "humor"),
    ('inauthor:Oesterheld', "historieta"),
    ('inauthor:Alberto Breccia', "historieta"),
    ('inauthor:Hergé Tintin', "aventura"),
    ('inauthor:Goscinny Asterix', "humor"),
    ('inauthor:Alan Moore', "novela gráfica"),
    ('inauthor:Neil Gaiman Sandman', "fantasía"),
    ('inauthor:Naoki Urasawa', "manga"),
    ('inauthor:Hayao Miyazaki', "manga"),
]


def _volumen(d, genero):
    v = d.get("volumeInfo") or {}
    if not d.get("id") or not v.get("title"): return None
    ide = 1_300_000_000 + zlib.crc32(d["id"].encode()) % 90_000_000     # estable para el mismo volumen
    anio = int((v.get("publishedDate") or "0")[:4] or 0) if (v.get("publishedDate") or "0")[:4].isdigit() else 0
    tapa = (v.get("imageLinks") or {}).get("thumbnail", "").replace("http://", "https://")
    c = Comic(ide, v["title"], anio, genero, (v.get("description") or "")[:600], ids_externos={"GoogleBooks": d["id"]}, poster=tapa, enlace=(v.get("infoLink") or "").replace("http://", "https://"),
              guionista=", ".join((v.get("authors") or [])[:2]), tomos=1, paginas_tomo=v.get("pageCount") or 120)
    if v.get("averageRating"): _puntaje(c, "GoogleBooks", v["averageRating"], v.get("ratingsCount"))
    return c


def cargar_googlebooks(get, destino=None):
    destino = destino if destino is not None else []
    clave = os.environ.get("GOOGLE_BOOKS_API_KEY")

    def consulta(a):
        q, genero = a
        params = {"q": q, "maxResults": 40, "printType": "books", "orderBy": "relevance"}
        if clave: params["key"] = clave
        try:
            items = get("https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(params)).get("items", [])
        except Exception:
            return
        # se prefieren los que tienen puntaje; se completan con algunos sin puntaje para dar variedad
        cs = [c for c in (_volumen(i, genero) for i in items) if c]
        con = [c for c in cs if c.puntajes_externos]
        sin = [c for c in cs if not c.puntajes_externos]
        destino.extend(con[:12] + sin[:max(0, 8 - len(con))])

    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(consulta, CONSULTAS_COMICS))
    return destino
