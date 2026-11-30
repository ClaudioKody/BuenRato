"""Catalogo con datos de ejemplo y busqueda/filtros/Top 10 (historia 2)."""
from .contenido import Pelicula, Serie, Libro, Comic, norm
from .puntajes import Fuente_puntaje, Puntaje_externo

FUENTES = {
    "TMDB": Fuente_puntaje(1, "TMDB", 1.0, "https://api.themoviedb.org", 10),
    "OMDb": Fuente_puntaje(2, "OMDb (IMDb)", 1.2, "https://www.omdbapi.com", 10),
    "OpenLibrary": Fuente_puntaje(3, "Open Library", 1.0, "https://openlibrary.org", 5),
    "ComicVine": Fuente_puntaje(4, "Comic Vine", 1.0, "https://comicvine.gamespot.com", 5),
    "GoogleBooks": Fuente_puntaje(6, "Google Books", 1.0, "https://www.googleapis.com/books/v1", 5),
}


# Cupos de la carga en vivo: 1530 titulos en total (incluidos los de ejemplo); mas cine y series, que son lo que mas se busca
CUPOS = {"pelicula": 700, "serie": 500, "libro": 200, "comic": 130}
TOTAL_MAX = 1600


class Catalogo:
    def __init__(self):
        self.titulos = []
        self._pid = 0

    def agregar(self, contenido, ids=None, **puntajes_crudos):
        contenido.ids_externos = ids or {}
        """puntajes_crudos: nombre_fuente=valor en la escala de esa fuente."""
        for nombre, valor in puntajes_crudos.items():
            f = FUENTES[nombre]; self._pid += 1
            contenido.puntajes_externos.append(Puntaje_externo(self._pid, f, f.normalizar_puntaje(valor), 1000))
        self.titulos.append(contenido); return contenido

    def agregar_item(self, contenido, forzar=False):
        """Agrega un titulo ya armado (catalogo en vivo). Evita duplicados por id y por titulo.
        Respeta los cupos por formato (1000 en total), salvo `forzar` (busquedas del usuario)."""
        if not contenido.titulo or self.por_id(contenido.id_contenido) or any(norm(t.titulo) == norm(contenido.titulo) and t.tipo == contenido.tipo for t in self.titulos):
            return False
        if not forzar and (len(self.titulos) >= TOTAL_MAX or sum(1 for t in self.titulos if t.tipo == contenido.tipo) >= CUPOS.get(contenido.tipo, 0)):
            return False
        self.titulos.append(contenido); return True

    def generos(self):
        """[{'valor': 'ciencia ficcion', 'nombre': 'ciencia ficción', 'cantidad': 12}] ordenado por cantidad."""
        g = {}
        for t in self.titulos:
            for nombre in t.todos_generos:
                k = norm(nombre)
                d = g.setdefault(k, {"valor": k, "nombre": nombre, "cantidad": 0})
                d["cantidad"] += 1
                if d["nombre"].isascii() and not nombre.isascii(): d["nombre"] = nombre
        return sorted(g.values(), key=lambda x: -x["cantidad"])

    def plataformas(self):
        """[{'nombre','logo','cantidad'}] de las plataformas con mas titulos."""
        d = {}
        for t in self.titulos:
            for x in (t.donde or {}).get('flatrate', []):
                e = d.setdefault(norm(x['n']), {"nombre": x['n'], "logo": x.get('logo', ''), "cantidad": 0}); e["cantidad"] += 1
        return sorted(d.values(), key=lambda e: -e["cantidad"])

    def por_id(self, id_contenido):
        return next((t for t in self.titulos if t.id_contenido == id_contenido), None)

    def actualizar_puntajes(self, fuentes):
        """H2: refresca los puntajes consultando las APIs. fuentes = {'TMDB': FuenteTMDB(), ...}.
        Si una API falla o no hay clave, se conserva el ultimo puntaje (degradacion elegante)."""
        informe = {'ok': 0, 'error': 0}
        for t in self.titulos:
            for nombre, fuente in fuentes.items():
                ide = t.ids_externos.get(nombre)
                if not ide: continue
                try:
                    valor = fuente.consultar_api(ide)
                except Exception:
                    informe['error'] += 1; continue
                existente = next((p for p in t.puntajes_externos if p.fuente.nombre_fuente == fuente.nombre_fuente), None)
                if existente: existente.actualizar_puntaje(valor)
                else:
                    self._pid += 1
                    t.puntajes_externos.append(Puntaje_externo(self._pid, fuente, fuente.normalizar_puntaje(valor)))
                informe['ok'] += 1
        return informe

    def por_categoria(self, tipo): return [t for t in self.titulos if t.tipo == tipo]

    def buscar(self, texto="", genero=None, anio_desde=None, puntaje_min=None, tipo=None, plataforma=None):
        res = []
        for t in self.titulos:
            if texto and norm(texto) not in norm(t.titulo): continue
            if genero and norm(genero) not in [norm(g) for g in t.todos_generos]: continue
            if anio_desde and t.anio < anio_desde: continue
            if puntaje_min and t.puntaje_unificado < puntaje_min: continue
            if tipo and t.tipo != tipo: continue
            if plataforma and norm(plataforma) not in [norm(x) for x in t.plataformas]: continue
            res.append(t)
        return res

    def top10(self, tipo):
        return sorted(self.por_categoria(tipo), key=lambda t: t.puntaje_unificado, reverse=True)[:10]


def catalogo_demo():
    c = Catalogo()
    c.agregar(Pelicula(1, "Interestelar", 2014, "ciencia ficcion", "Un viaje para salvar a la humanidad.", director="C. Nolan", duracion_min=169, plataforma="Streaming"), ids={'TMDB':'movie/157336','OMDb':'tt0816692'}, TMDB=8.4, OMDb=8.7)
    c.agregar(Pelicula(2, "Parasitos", 2019, "suspenso", "Dos familias, una casa.", director="Bong Joon-ho", duracion_min=132, plataforma="Streaming"), ids={'TMDB':'movie/496243','OMDb':'tt6751668'}, TMDB=8.5, OMDb=8.5)
    c.agregar(Pelicula(3, "Mi Vecino Totoro", 1988, "animacion", "Dos hermanas y un espiritu del bosque.", director="H. Miyazaki", duracion_min=86, plataforma="Streaming"), ids={'TMDB':'movie/8392','OMDb':'tt0096283'}, TMDB=8.1, OMDb=8.1)
    c.agregar(Serie(4, "Dark", 2017, "suspenso", "Viajes en el tiempo en un pueblo aleman.", temporadas=3, episodios=26, duracion_episodio=55, plataforma="Streaming"), ids={'TMDB':'tv/70523','OMDb':'tt5753856'}, TMDB=8.4, OMDb=8.7)
    c.agregar(Serie(5, "Chernobyl", 2019, "drama", "El desastre nuclear de 1986.", temporadas=1, episodios=5, duracion_episodio=65, plataforma="Streaming"), ids={'TMDB':'tv/87108','OMDb':'tt7366338'}, TMDB=8.7, OMDb=9.4)
    c.agregar(Libro(6, "El Eternauta", 1957, "ciencia ficcion", "Una nevada mortal cae sobre Buenos Aires.", autor="H. G. Oesterheld", paginas=350, editorial="Planeta"), OpenLibrary=4.4)
    c.agregar(Libro(7, "Ficciones", 1944, "fantasia", "Cuentos de J. L. Borges.", autor="J. L. Borges", paginas=200, editorial="Sur"), OpenLibrary=4.5)
    c.agregar(Libro(8, "Rayuela", 1963, "novela", "La novela de Cortazar.", autor="J. Cortazar", paginas=600, editorial="Sudamericana"), OpenLibrary=4.2)
    c.agregar(Comic(9, "Maus", 1991, "drama", "Memoria del Holocausto.", guionista="A. Spiegelman", dibujante="A. Spiegelman", tomos=2, paginas_tomo=150), ComicVine=4.8)
    c.agregar(Comic(10, "Watchmen", 1987, "ciencia ficcion", "Heroes en un mundo al limite.", guionista="A. Moore", dibujante="D. Gibbons", tomos=1, paginas_tomo=410), ComicVine=4.7)
    return c
