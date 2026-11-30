"""Superclase Contenido y subclases (herencia + polimorfismo)."""
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

def norm(texto):
    """Minusculas y sin tildes, para comparar textos ('Ciencia ficción' == 'ciencia ficcion')."""
    t = unicodedata.normalize("NFD", (texto or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


PAGINAS_POR_HORA_LIBRO = 40
PAGINAS_POR_HORA_COMIC = 60


@dataclass
class Contenido(ABC):
    id_contenido: int
    titulo: str
    anio: int
    genero: str
    sinopsis: str = ""
    id_externo: str = ""
    ids_externos: dict = field(default_factory=dict)        # {'TMDB': 'movie/157336', 'OMDb': 'tt0816692'}
    puntajes_externos: list = field(default_factory=list)   # lista de Puntaje_externo
    resenas: list = field(default_factory=list)             # lista de Resena
    generos_extra: list = field(default_factory=list)       # otros generos (multi-genero)
    poster: str = ""                                       # URL de la tapa o poster
    comunidad: tuple = None                                 # (cantidad, promedio 1-5) leido de la base
    donde: dict = None                                      # donde verlo: {'region','link','flatrate':[{'n','logo'}],'rent':[],'buy':[]}
    enlace: str = ""                                        # pagina del libro/comic en su fuente

    tipo = "contenido"

    @abstractmethod
    def estimar_tiempo(self) -> int:
        """Minutos necesarios para consumir el titulo (polimorfismo 1)."""

    @abstractmethod
    def mostrar_ficha(self) -> str:
        """Ficha especifica de cada formato (polimorfismo 2)."""

    def cabe_en(self, minutos) -> bool:
        """True si se puede consumir en `minutos` (de una sentada)."""
        return self.estimar_tiempo() <= minutos

    def plan(self, minutos):
        """Plan por sesiones; solo las series lo usan (un capitulo por dia)."""
        return None

    @property
    def plataformas(self):
        """Nombres de las plataformas donde se ve por suscripcion (sin repetir)."""
        return [x['n'] for x in (self.donde or {}).get('flatrate', [])]

    @property
    def todos_generos(self):
        return [g for g in [self.genero, *self.generos_extra] if g]

    def to_dict(self, detalle=False, minutos=None):
        d = {'id': self.id_contenido, 'tipo': self.tipo, 'titulo': self.titulo, 'anio': self.anio,
             'genero': self.genero, 'generos': self.todos_generos[:3], 'poster': self.poster, 'tiempo_min': self.estimar_tiempo(), 'puntaje': self.puntaje_unificado}
        pl = self.plan(minutos) if minutos else None
        if pl: d['plan'] = pl
        if self.donde and self.donde.get('flatrate'): d['plat'] = [x['n'] for x in self.donde['flatrate'][:2]]
        if detalle:
            d.update(sinopsis=self.sinopsis, serie=self._serie(), donde=self.donde, enlace=self.enlace, ficha=self.mostrar_ficha(),
                     fuentes=[{'fuente': p.fuente.nombre_fuente, 'valor': p.valor_normalizado} for p in self.puntajes_externos],
                     resenas=len(self.resenas))
        return d

    @property
    def puntaje_unificado(self) -> float:
        return self.calcular_puntaje_unificado()

    def calcular_puntaje_unificado(self) -> float:
        """Promedio ponderado (0-100) de las fuentes externas y de las resenas."""
        total, peso_total = 0.0, 0.0
        for p in self.puntajes_externos:
            total += p.valor_normalizado * p.fuente.peso
            peso_total += p.fuente.peso
        n, prom = (len(self.resenas), sum(r.puntuacion for r in self.resenas) / len(self.resenas)) if self.resenas \
            else (self.comunidad or (0, 0))
        if n:
            comunidad = prom * 20
            peso_com = 0.5 + 0.1 * min(n, 5)   # la comunidad gana peso con mas resenas
            total += comunidad * peso_com
            peso_total += peso_com
        return round(total / peso_total, 1) if peso_total else 0.0

    def _serie(self):
        return None

    def _base(self) -> str:
        return (f"{self.titulo} ({self.anio}) - {self.genero} | "
                f"Puntaje Buen Rato: {self.puntaje_unificado}/100")


@dataclass
class Pelicula(Contenido):
    director: str = ""
    duracion_min: int = 0
    plataforma: str = ""
    tipo = "pelicula"

    def estimar_tiempo(self): return self.duracion_min
    def mostrar_ficha(self):
        return f"{self._base()}\n  Director: {self.director} | {self.duracion_min} min | {self.plataforma}"


@dataclass
class Serie(Contenido):
    temporadas: int = 1
    episodios: int = 1
    duracion_episodio: int = 45
    plataforma: str = ""
    tipo = "serie"

    def estimar_tiempo(self): return self.episodios * self.duracion_episodio

    def _serie(self):
        return {'ep_min': self.duracion_episodio, 'episodios': self.episodios, 'temporadas': self.temporadas}

    def cabe_en(self, minutos):
        """Una serie entra si un CAPITULO cabe en el tiempo disponible (se mira de a un capitulo por dia);
        con tiempos largos (fin de semana) se pide que entre completa."""
        return self.duracion_episodio <= minutos if minutos <= 120 else self.estimar_tiempo() <= minutos

    def plan(self, minutos):
        if not minutos or self.duracion_episodio > minutos: return None
        por_dia = max(1, minutos // max(1, self.duracion_episodio))
        dias = -(-self.episodios // por_dia)
        return {'ep_min': self.duracion_episodio, 'por_dia': por_dia, 'dias': dias, 'episodios': self.episodios,
                'temporadas': self.temporadas,
                'texto': f"{por_dia} cap{'s' if por_dia > 1 else ''}/día de {self.duracion_episodio} min · {dias} día{'s' if dias != 1 else ''}"}
    def mostrar_ficha(self):
        return f"{self._base()}\n  {self.temporadas} temporadas, {self.episodios} episodios | {self.plataforma}"


@dataclass
class Libro(Contenido):
    autor: str = ""
    paginas: int = 0
    editorial: str = ""
    tipo = "libro"

    def estimar_tiempo(self): return round(self.paginas / PAGINAS_POR_HORA_LIBRO * 60)
    def mostrar_ficha(self):
        return f"{self._base()}\n  Autor: {self.autor} | {self.paginas} paginas | {self.editorial}"


@dataclass
class Comic(Contenido):
    guionista: str = ""
    dibujante: str = ""
    tomos: int = 1
    paginas_tomo: int = 100
    tipo = "comic"

    def estimar_tiempo(self): return round(self.tomos * self.paginas_tomo / PAGINAS_POR_HORA_COMIC * 60)
    def mostrar_ficha(self):
        return f"{self._base()}\n  Guion: {self.guionista} | Dibujo: {self.dibujante} | {self.tomos} tomos"
