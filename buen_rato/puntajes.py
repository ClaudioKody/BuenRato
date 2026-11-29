"""Fuente_puntaje y Puntaje_externo (bajo acoplamiento: Contenido no conoce a cada API)."""
from dataclasses import dataclass


@dataclass
class Fuente_puntaje:
    id_fuente: int
    nombre_fuente: str
    peso: float            # importancia de la fuente en el promedio
    url_api: str = ""
    escala_max: float = 10  # escala propia de la fuente (10, 100, 5...)

    def normalizar_puntaje(self, valor: float) -> float:
        """Lleva el puntaje de la fuente a la escala 0-100."""
        return round(valor / self.escala_max * 100, 1)

    def consultar_api(self, id_externo: str) -> float:
        """Punto de integracion con la API real (TMDB, OMDb, Open Library...).
        En el prototipo se reemplaza por un cliente simulado (ver catalogo.py)."""
        raise NotImplementedError("Conectar el cliente HTTP de la fuente")


@dataclass
class Puntaje_externo:
    id_puntaje: int
    fuente: Fuente_puntaje
    valor_normalizado: float
    cantidad_votos: int = 0

    def actualizar_puntaje(self, valor_crudo: float, votos: int = 0):
        self.valor_normalizado = self.fuente.normalizar_puntaje(valor_crudo)
        self.cantidad_votos = votos
