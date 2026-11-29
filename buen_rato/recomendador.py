"""Recomendador (historia 4) y Asistente_IA (historia 5). Cohesion: el asistente delega."""
import random
from dataclasses import dataclass, field

TIEMPOS = {"30 min": 30, "1 a 2 horas": 120, "fin de semana": 600}


class Recomendador:
    def __init__(self, catalogo):
        self.catalogo = catalogo

    def filtrar_por_tiempo(self, minutos, tipo=None, genero=None):
        return [t for t in self.catalogo.titulos
                if t.estimar_tiempo() <= minutos
                and (not tipo or t.tipo == tipo)
                and (not genero or t.genero.lower() == genero.lower())]

    def generar_recomendacion(self, tiempo, tipo=None, genero=None, usuario=None, cantidad=5):
        minutos = TIEMPOS.get(tiempo, tiempo)
        candidatos = self.filtrar_por_tiempo(minutos, tipo, genero)
        if usuario:  # no repetir lo que ya esta en su lista como terminado
            vistos = {i.contenido.id_contenido for i in usuario.mi_lista.visualizar_lista("terminado")}
            candidatos = [c for c in candidatos if c.id_contenido not in vistos]
        return sorted(candidatos, key=lambda t: t.puntaje_unificado, reverse=True)[:cantidad]

    def sorprendeme(self, tiempo="fin de semana", usuario=None):
        c = self.generar_recomendacion(tiempo, usuario=usuario, cantidad=100)
        return random.choice(c) if c else None


class ProveedorIA:
    """Interfaz del proveedor de IA. Reemplazar por la API real (Claude, OpenAI, etc.)."""
    def responder(self, mensaje: str, candidatos: list) -> dict:
        raise NotImplementedError


class IASimulada(ProveedorIA):
    """Simula la IA: elige hasta 3 del catalogo validado y explica el motivo."""
    def responder(self, mensaje, candidatos):
        elegidos = candidatos[:3]
        return {"ids": [c.id_contenido for c in elegidos],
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
        minutos = self._minutos(mensaje)
        genero = next((g for g in {t.genero for t in self.recomendador.catalogo.titulos} if g in mensaje.lower()), None)
        return self.recomendador.generar_recomendacion(minutos, genero=genero, usuario=usuario, cantidad=10)

    @staticmethod
    def _minutos(mensaje):
        import re
        m = re.search(r"(\d+)\s*(hora|horas|h|min|minutos)", mensaje.lower())
        if not m: return 120
        n = int(m.group(1)); return n * 60 if m.group(2).startswith("h") else n

    def enviar_mensaje(self, usuario, mensaje):
        candidatos = self.construir_contexto(usuario, mensaje)
        r = self.proveedor.responder(mensaje, candidatos)
        validos = {c.id_contenido: c for c in candidatos}
        # validacion: se descarta cualquier sugerencia que no exista en el catalogo
        sugeridos = [validos[i] for i in r["ids"] if i in validos][:3]
        resp = {"aviso": AVISO_IA, "sugerencias": [(s, r["motivo"].get(s.id_contenido, "")) for s in sugeridos]}
        self.historial.append((mensaje, resp)); return resp

    def borrar_historial(self): self.historial.clear()
