"""Capa de servicio: catalogo, puntajes, IA y base de datos segun las claves disponibles.
Vercel es 'sin estado': lo que se cachea aqui es solo una optimizacion."""
import os, time
from . import apis, db
from .catalogo import catalogo_demo
from .recomendador import Recomendador, Asistente_IA, IASimulada
from .usuario import Usuario

_cache = {"cat": None, "t": 0, "com": 0}
TTL = 6 * 3600       # puntajes de APIs externas
TTL_COMUNIDAD = 120  # resumen de resenas de la comunidad


def fuentes_disponibles():
    f = {}
    if os.environ.get("TMDB_API_KEY"): f["TMDB"] = apis.FuenteTMDB()
    if os.environ.get("OMDB_API_KEY"): f["OMDb"] = apis.FuenteOMDb()
    return f


def base():
    """Devuelve el cliente de la base o None si no esta configurada (modo demo)."""
    return db.Supabase() if db.configurada() else None


def catalogo():
    if _cache["cat"] is None or time.time() - _cache["t"] > TTL:
        c = catalogo_demo(); f = fuentes_disponibles()
        c.estado_apis = c.actualizar_puntajes(f) if f else {"ok": 0, "error": 0, "nota": "sin claves: datos de ejemplo"}
        _cache.update(cat=c, t=time.time(), com=0)
    c = _cache["cat"]
    if time.time() - _cache["com"] > TTL_COMUNIDAD:
        _cache["com"] = time.time()
        b = base()
        if b:
            try:
                for fila in b.leer("resumen_resenas"):
                    t = c.por_id(fila["contenido_id"])
                    if t: t.comunidad = (fila["cantidad"], float(fila["promedio"]))
            except Exception:
                pass          # sin base se conserva el ultimo resumen
    return c


def usuario_de_token(token):
    """Arma un Usuario del dominio con su lista (para no repetir lo ya terminado)."""
    b = base()
    if not (b and token): return None
    try:
        u = Usuario(0, "", "")
        cat = catalogo()
        for fila in b.leer("mi_lista", token):
            t = cat.por_id(fila["contenido_id"])
            if t:
                u.mi_lista.agregar_titulo(t); u.mi_lista.cambiar_estado(t, fila["estado"])
        return u
    except Exception:
        return None


def asistente(simulada=False):
    proveedor = apis.IAGemini() if (os.environ.get("GEMINI_API_KEY") and not simulada) else IASimulada()
    return Asistente_IA(Recomendador(catalogo()), proveedor=proveedor)
