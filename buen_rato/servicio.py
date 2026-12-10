"""Capa de servicio: catalogo en vivo, puntajes, IA y base de datos segun las claves disponibles.
Vercel es 'sin estado': lo que se cachea aqui es solo una optimizacion."""
import os
import time
from . import apis, db, fuentes_vivas as vivas
from .catalogo import catalogo_demo
from .recomendador import Recomendador, Asistente_IA, IASimulada
from .usuario import Usuario

_cache = {"cat": None, "t": 0, "com": 0}
TTL = 6 * 3600       # catalogo y puntajes de APIs externas
TTL_COMUNIDAD = 120  # resumen de resenas de la comunidad


def sin_red():
    """BUEN_RATO_OFFLINE=1 desactiva toda llamada externa (pruebas y modo demo)."""
    return os.environ.get("BUEN_RATO_OFFLINE") == "1"


def fuentes_disponibles():
    f = {}
    if os.environ.get("TMDB_API_KEY"): f["TMDB"] = apis.FuenteTMDB()
    if os.environ.get("OMDB_API_KEY"): f["OMDb"] = apis.FuenteOMDb()
    return f


def base():
    """Devuelve el cliente de la base o None si no esta configurada (modo demo)."""
    return db.Supabase() if db.configurada() else None


PRESUPUESTO = 9   # segundos maximos esperando al catalogo en vivo en la primera visita
_vivos = {"items": [], "usados": 0, "ex": None}


def _fusionar(c):
    """Suma al catalogo los titulos que ya llegaron (la carga sigue en segundo plano)."""
    n = len(_vivos["items"])
    for t in _vivos["items"][_vivos["usados"]:n]:
        c.agregar_item(t)
    _vivos["usados"] = n


def _cargar_vivo(c):
    """Lanza la carga de TMDB y Open Library en paralelo y espera hasta PRESUPUESTO segundos.
    Lo que falte se va sumando solo en las proximas consultas."""
    from concurrent.futures import ThreadPoolExecutor, wait
    _vivos.update(items=[], usados=0)
    ex = ThreadPoolExecutor(max_workers=3)
    tareas = []
    if os.environ.get("TMDB_API_KEY"): tareas.append(ex.submit(vivas.cargar_tmdb, apis.http_get, _vivos["items"]))
    tareas.append(ex.submit(vivas.cargar_openlibrary, apis.http_get, _vivos["items"]))
    tareas.append(ex.submit(vivas.cargar_googlebooks, apis.http_get, _vivos["items"]))
    _vivos["ex"] = ex
    _, pendientes = wait(tareas, timeout=PRESUPUESTO)
    ex.shutdown(wait=False)
    _fusionar(c)
    return bool(pendientes)


def _contar(c):
    n = {"pelicula": 0, "serie": 0, "libro": 0, "comic": 0}
    for t in c.titulos: n[t.tipo] += 1
    return n


def catalogo():
    if _cache["cat"] is None or time.time() - _cache["t"] > TTL:
        c = catalogo_demo()
        if sin_red():
            c.estado_apis = {"ok": 0, "error": 0, "nota": "modo sin red: datos de ejemplo"}
        else:
            f = fuentes_disponibles()
            c.estado_apis = c.actualizar_puntajes(f) if f else {"ok": 0, "error": 0}
            lento = _cargar_vivo(c)
            if lento: c.estado_apis["nota"] = "el catálogo sigue cargando en segundo plano"
            if not f: c.estado_apis["nota"] = "sin clave de TMDB/OMDb: faltan peliculas y series en vivo"
        _cache.update(cat=c, t=time.time(), com=0)
    c = _cache["cat"]
    if _vivos["usados"] < len(_vivos["items"]):
        _fusionar(c)
    c.estado_apis["catalogo_en_vivo"] = _contar(c)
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


def resolver(id_contenido, titulo=None):
    """Titulo por id. Cada instancia del servidor tiene su propio catalogo en memoria, asi que si no esta
    (carga parcial, otra instancia, Mi Lista fuera del top) se recupera de su fuente: TMDB, Open Library o Google Books."""
    c = catalogo()
    t = c.por_id(id_contenido)
    if t or sin_red(): return t
    if os.environ.get("TMDB_API_KEY"): t = vivas.detalle_por_id(apis.http_get, id_contenido)
    t = t or vivas.libro_por_id(apis.http_get, id_contenido, titulo)
    if t: c.agregar_item(t, forzar=True)
    return t


def buscar_vivo(texto):
    """Busca en TMDB y Open Library y suma lo encontrado al catalogo en memoria."""
    if sin_red() or len(texto) < 3: return
    c = catalogo(); lotes = []
    if os.environ.get("TMDB_API_KEY"): lotes.append(vivas.buscar_tmdb(apis.http_get, texto))
    lotes.append(vivas.buscar_libros(apis.http_get, texto))
    for lote in lotes:
        for t in lote: c.agregar_item(t, forzar=True)


def completar_con_omdb(t):
    """Al abrir la ficha, suma el puntaje de IMDb (OMDb) si todavia no esta (cuida el limite diario)."""
    ide = t.ids_externos.get("OMDb")
    if sin_red() or not ide or not os.environ.get("OMDB_API_KEY"): return
    if any(p.fuente.nombre_fuente == "OMDb (IMDb)" for p in t.puntajes_externos): return
    try:
        f = apis.FuenteOMDb(); valor = f.consultar_api(ide)
        from .puntajes import Puntaje_externo
        t.puntajes_externos.append(Puntaje_externo(0, f, f.normalizar_puntaje(valor), 0))
    except Exception:
        pass


def usuario_de_token(token):
    """Arma un Usuario del dominio con su lista (para no repetir lo ya terminado)."""
    b = base()
    if not (b and token): return None
    try:
        u = Usuario(0, "", "")
        for fila in b.leer("mi_lista", token):
            t = resolver(fila["contenido_id"])
            if t:
                u.mi_lista.agregar_titulo(t); u.mi_lista.cambiar_estado(t, fila["estado"])
        return u
    except Exception:
        return None


def asistente(simulada=False):
    proveedor = apis.IAGemini() if (os.environ.get("GEMINI_API_KEY") and not simulada and not sin_red()) else IASimulada()
    return Asistente_IA(Recomendador(catalogo()), proveedor=proveedor)
