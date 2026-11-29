"""Recomendador (historia 4) y Asistente_IA (historia 5). Cohesion: el asistente delega."""
import random, re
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
                if t.estimar_tiempo() <= minutos
                and (not tipo or t.tipo == tipo)
                and (not genero or norm(t.genero) == norm(genero))]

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


class ProveedorIA:
    """Interfaz del proveedor de IA. Reemplazar por la API real (Gemini, Claude, OpenAI...)."""
    def responder(self, mensaje: str, candidatos: list, historial: list = None) -> dict:
        raise NotImplementedError


class IASimulada(ProveedorIA):
    """Simula la IA sin red: elige hasta 3 variados del catalogo validado y explica el motivo."""
    def responder(self, mensaje, candidatos, historial=None):
        elegidos = diversificar(candidatos, 3)
        if not elegidos:
            return {"respuesta": "No encontre nada que entre en ese tiempo. Proba con mas horas o otro formato.", "ids": [], "motivo": {}}
        return {"respuesta": "Mirá lo que encontré para vos:",
                "ids": [c.id_contenido for c in elegidos],
                "motivo": {c.id_contenido: f"Entra en tu tiempo ({c.estimar_tiempo()} min) y tiene {c.puntaje_unificado}/100."
                           for c in elegidos}}


AVISO_IA = "Soy una IA: mis sugerencias son orientativas."


@dataclass
class Asistente_IA:
    recomendador: Recomendador
    proveedor: ProveedorIA = field(default_factory=IASimulada)
    historial: list = field(default_factory=list)
    modelo_ia: str = "simulado"

    def construir_contexto(self, usuario, mensaje):
        m = norm(mensaje)
        tipo = next((t for t, palabras in TIPOS_PALABRAS.items() if any(p in m for p in palabras)), None)
        genero = next((g["valor"] for g in self.recomendador.catalogo.generos() if g["valor"] in m), None)
        minutos = self._minutos(m)
        r = self.recomendador.generar_recomendacion(minutos, tipo=tipo, genero=genero, usuario=usuario, cantidad=30)
        if not r and genero:     # si ese genero no entra en ese tiempo, se relaja el genero antes de rendirse
            r = self.recomendador.generar_recomendacion(minutos, tipo=tipo, usuario=usuario, cantidad=30)
        return r

    @staticmethod
    def _minutos(m):
        if "fin de semana" in m or "finde" in m: return 600
        r = re.search(r"(\d+)\s*(hora|horas|hs|h|min|minutos)\b", m)
        if r:
            n = int(r.group(1)); return n * 60 if r.group(2).startswith("h") else n
        if "media hora" in m: return 30
        if "un rato" in m or "un ratito" in m: return 90
        return 180

    def enviar_mensaje(self, usuario, mensaje, historial=None):
        candidatos = self.construir_contexto(usuario, mensaje)
        r = self.proveedor.responder(mensaje, candidatos, historial or [])
        validos = {c.id_contenido: c for c in candidatos}
        # validacion: se descarta cualquier sugerencia que no exista en el catalogo
        sugeridos = [validos[i] for i in r.get("ids", []) if i in validos][:3]
        resp = {"aviso": AVISO_IA, "texto": r.get("respuesta", ""),
                "sugerencias": [(s, r.get("motivo", {}).get(s.id_contenido, "")) for s in sugeridos]}
        self.historial.append((mensaje, resp)); return resp

    def borrar_historial(self): self.historial.clear()
