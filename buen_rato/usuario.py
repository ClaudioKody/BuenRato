"""Usuario, Resena y Mi_Lista (historias 1 y 3)."""
import hashlib
import os
import re
from dataclasses import dataclass, field
from datetime import datetime

ESTADOS = ("pendiente", "en curso", "terminado")


class ErrorBuenRato(Exception):
    pass


@dataclass
class Resena:
    id_resena: int
    usuario: "Usuario"
    contenido: object
    puntuacion: int          # 1 a 5 estrellas
    comentario: str = ""
    fecha_hora: datetime = field(default_factory=datetime.now)

    def editar_resena(self, puntuacion=None, comentario=None):
        if puntuacion is not None:
            self._validar(puntuacion); self.puntuacion = puntuacion
        if comentario is not None:
            self.comentario = comentario

    @staticmethod
    def _validar(p):
        if not 1 <= p <= 5:
            raise ErrorBuenRato("La puntuacion debe ser de 1 a 5 estrellas")


@dataclass
class ItemLista:
    contenido: object
    estado: str = "pendiente"
    fecha_agregado: datetime = field(default_factory=datetime.now)


class Mi_Lista:
    def __init__(self):
        self.items = {}

    def agregar_titulo(self, contenido):
        if contenido.id_contenido in self.items:
            raise ErrorBuenRato("El titulo ya esta en tu lista")
        self.items[contenido.id_contenido] = ItemLista(contenido)

    def cambiar_estado(self, contenido, estado):
        if estado not in ESTADOS:
            raise ErrorBuenRato(f"Estado invalido: {estado}")
        self._item(contenido).estado = estado

    def quitar_titulo(self, contenido):
        self._item(contenido); del self.items[contenido.id_contenido]

    def visualizar_lista(self, estado=None):
        return [i for i in self.items.values() if estado in (None, i.estado)]

    def _item(self, contenido):
        if contenido.id_contenido not in self.items:
            raise ErrorBuenRato("El titulo no esta en tu lista")
        return self.items[contenido.id_contenido]


@dataclass
class Usuario:
    id_usuario: int
    nombre: str
    correo: str
    _hash: str = ""
    _sal: bytes = b""
    generos_favoritos: list = field(default_factory=list)
    formatos_favoritos: list = field(default_factory=list)
    plan: str = "gratuito"
    sesion_activa: bool = False
    mi_lista: Mi_Lista = field(default_factory=Mi_Lista)
    resenas: list = field(default_factory=list)

    @staticmethod
    def _hashear(contrasena, sal):
        return hashlib.pbkdf2_hmac("sha256", contrasena.encode(), sal, 100_000).hex()

    @classmethod
    def registrarse(cls, id_usuario, nombre, correo, contrasena):
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
            raise ErrorBuenRato("Correo invalido")
        if len(contrasena) < 6:
            raise ErrorBuenRato("La contrasena debe tener al menos 6 caracteres")
        sal = os.urandom(16)
        return cls(id_usuario, nombre, correo, cls._hashear(contrasena, sal), sal)

    def iniciar_sesion(self, correo, contrasena):
        if correo != self.correo or self._hashear(contrasena, self._sal) != self._hash:
            raise ErrorBuenRato("Correo o contrasena incorrectos")
        self.sesion_activa = True

    def cerrar_sesion(self):
        self.sesion_activa = False

    def elegir_preferencias(self, generos, formatos):
        self.generos_favoritos, self.formatos_favoritos = list(generos), list(formatos)

    def crear_resena(self, id_resena, contenido, puntuacion, comentario=""):
        Resena._validar(puntuacion)
        r = Resena(id_resena, self, contenido, puntuacion, comentario)
        self.resenas.append(r); contenido.resenas.append(r)   # suma al puntaje unificado
        return r

    def eliminar_resena(self, resena):
        self.resenas.remove(resena); resena.contenido.resenas.remove(resena)
