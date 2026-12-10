"""Recomendador (historia 4) y Asistente_IA (historia 5). Cohesion: el asistente delega."""
import random
import re
from dataclasses import dataclass, field
from .contenido import norm

TIEMPOS = {"30 min": 30, "1 a 2 horas": 120, "fin de semana": 600}
TIPOS_PALABRAS = {"pelicula": ("pelicula", "peli", "film", "cine"), "serie": ("serie", "temporada", "maraton"),
                  "libro": ("libro", "novela", "leer", "lectura"), "comic": ("comic", "historieta", "manga", "novela grafica")}


def diversificar(lista, cantidad):
    """Intercala los formatos (pelicula, serie, libro, comic) conservando el orden por puntaje."""
    grupos = {}
    for t in lista: grupos.setdefault(t.tipo, []).append(t)
    out = []
    while len(out) < cantidad and any(grupos.values()):
        for g in list(grupos.values()):
            if g and len(out) < cantidad: out.append(g.pop(0))
    return out


class Recomendador:
    def __init__(self, catalogo):
        self.catalogo = catalogo

    def filtrar_por_tiempo(self, minutos, tipo=None, genero=None):
        return [t for t in self.catalogo.titulos
                if t.cabe_en(minutos)
                and (not tipo or t.tipo == tipo)
                and (not genero or norm(genero) in [norm(g) for g in t.todos_generos])]

    def generar_recomendacion(self, tiempo, tipo=None, genero=None, usuario=None, cantidad=5):
        minutos = TIEMPOS.get(tiempo, tiempo)
        candidatos = self.filtrar_por_tiempo(minutos, tipo, genero)
        if usuario:  # no repetir lo que ya esta en su lista (terminado)
            vistos = {i.contenido.id_contenido for i in usuario.mi_lista.visualizar_lista("terminado")}
            candidatos = [c for c in candidatos if c.id_contenido not in vistos]
        candidatos.sort(key=lambda t: t.puntaje_unificado, reverse=True)
        return candidatos[:cantidad] if tipo else diversificar(candidatos, cantidad)

    def sorprendeme(self, tiempo="fin de semana", usuario=None):
        c = self.generar_recomendacion(tiempo, usuario=usuario, cantidad=200)
        buenos = [t for t in c if t.puntaje_unificado >= 70] or c
        return random.choice(buenos) if buenos else None


SALUDOS = ("hola", "buenas", "buen dia", "buenos dias", "buenas tardes", "buenas noches", "que tal", "gracias", "genial", "perfecto", "chau")
CHIPS_BASE = ["Otra opción", "Algo más corto", "Una serie", "Un libro", "Algo para reírme", "Sorprendeme"]


def muestrear(pool, n=100):
    """Muestra variada del pool: mezcla formatos y elige al azar entre lo mejor puntuado,
    para que el asistente no proponga siempre lo mismo."""
    grupos = {}
    for t in pool: grupos.setdefault(t.tipo, []).append(t)
    if not grupos: return []
    cuotas = {"pelicula": .35, "serie": .25, "libro": .25, "comic": .15} if len(grupos) > 1 else {k: 1 for k in grupos}
    out = []
    for tipo, lista in grupos.items():
        lista.sort(key=lambda t: t.puntaje_unificado, reverse=True)
        top = lista[:max(10, int(len(lista) * .7))]
        out += random.sample(top, min(len(top), max(5, int(n * cuotas.get(tipo, .2)))))
    return sorted(out, key=lambda t: t.puntaje_unificado, reverse=True)


class ProveedorIA:
    """Interfaz del proveedor de IA. Reemplazar por la API real (Gemini, Claude, OpenAI...)."""
    def responder(self, mensaje: str, candidatos: list, historial: list = None, contexto: dict = None) -> dict:
        raise NotImplementedError


def _motivo(c, minutos=None):
    pl = c.plan(minutos) if minutos else None
    if pl: return f"{c.genero.capitalize()}: {pl['texto']}. {c.puntaje_unificado}/100."
    return f"{c.genero.capitalize()}, {c.estimar_tiempo()} min, {c.puntaje_unificado}/100."


class IASimulada(ProveedorIA):
    """Simula la IA sin red: elige hasta 3 variados del catalogo validado y explica el motivo."""
    def responder(self, mensaje, candidatos, historial=None, contexto=None):
        m = norm(mensaje)
        if any(m.startswith(x) or m == x for x in SALUDOS) and len(m) < 25:
            return {"respuesta": "¡Hola! Contame cuánto tiempo tenés y qué tenés ganas de ver o leer. 🍿", "ids": [], "motivo": {}, "chips": CHIPS_BASE[:4]}
        elegidos = diversificar(candidatos, 3)
        if not elegidos:
            return {"respuesta": "No encontré nada con eso. Probá con más tiempo u otro formato.", "ids": [], "motivo": {}, "chips": CHIPS_BASE[:4]}
        intro = "No tenía justo eso, pero mirá estas opciones:" if (contexto or {}).get("relajado") else "Mirá lo que encontré para vos:"
        return {"respuesta": intro, "ids": [c.id_contenido for c in elegidos],
                "motivo": {c.id_contenido: _motivo(c, (contexto or {}).get("minutos")) for c in elegidos},
                "chips": CHIPS_BASE[:5]}


AVISO_IA = "Soy una IA: mis sugerencias son orientativas."


@dataclass
class Asistente_IA:
    recomendador: Recomendador
    proveedor: ProveedorIA = field(default_factory=IASimulada)
    historial: list = field(default_factory=list)
    modelo_ia: str = "simulado"

    @staticmethod
    def _minutos(m):
        """Minutos si el usuario los menciono; None si no hay un tiempo explicito."""
        if "fin de semana" in m or "finde" in m: return 600
        r = re.search(r"(\d+)\s*(hora|horas|hs|h|min|minutos)\b", m)
        if r:
            n = int(r.group(1)); return n * 60 if r.group(2).startswith("h") else n
        if "media hora" in m: return 30
        if "un rato" in m or "un ratito" in m or "esta noche" in m: return 120
        return None

    def construir_contexto(self, usuario, mensaje, excluir=()):
        """Arma el grupo de candidatos para esta consulta. Devuelve (candidatos, contexto)."""
        m = norm(mensaje)
        cat = self.recomendador.catalogo
        minutos = self._minutos(m)
        tipo = next((t for t, palabras in TIPOS_PALABRAS.items() if any(p in m for p in palabras)), None)
        genero = next((g["valor"] for g in cat.generos() if len(g["valor"]) > 3 and g["valor"] in m), None)
        vistos = set(excluir)
        if usuario:
            vistos |= {i.contenido.id_contenido for i in usuario.mi_lista.visualizar_lista("terminado")}

        def pool(min_, tipo_, gen_, ex=vistos):
            return [t for t in cat.titulos if t.id_contenido not in ex
                    and (not min_ or t.cabe_en(min_)) and (not tipo_ or t.tipo == tipo_)
                    and (not gen_ or norm(gen_) in [norm(g) for g in t.todos_generos])]

        p, relajado = pool(minutos, tipo, genero), False
        for paso in ((minutos, tipo, None), (minutos, None, None), (None, tipo, None), (None, None, None)):
            if len(p) >= 6: break
            p, relajado = pool(*paso), True
        if len(p) < 3: p = pool(None, None, None, ex=set()); relajado = True      # sin exclusiones si no queda nada
        return muestrear(p, 100), {"minutos": minutos, "tipo": tipo, "genero": genero, "relajado": relajado}

    def enviar_mensaje(self, usuario, mensaje, historial=None):
        historial = historial or []
        previos = [i for h in historial for i in (h.get("ids") or []) if isinstance(i, int)]
        candidatos, ctx = self.construir_contexto(usuario, mensaje, previos)
        r = self.proveedor.responder(mensaje, candidatos, historial, ctx)
        validos = {c.id_contenido: c for c in candidatos}
        # validacion: se descarta cualquier sugerencia que no exista en el catalogo
        sugeridos = [validos[i] for i in r.get("ids", []) if i in validos][:3]
        chips = [str(c)[:40] for c in r.get("chips", []) if str(c).strip()][:5] or CHIPS_BASE[:4]
        resp = {"aviso": AVISO_IA, "texto": r.get("respuesta", ""), "chips": chips, "minutos": ctx.get("minutos"),
                "sugerencias": [(s, r.get("motivo", {}).get(s.id_contenido, "")) for s in sugeridos]}
        self.historial.append((mensaje, resp)); return resp

    def borrar_historial(self): self.historial.clear()
