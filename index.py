"""Aplicacion WSGI de Buen Rato (Vercel detecta `app` en index.py). Rutas: /api/<accion>; el resto sirve /public."""
import json, os, sys
from urllib.parse import urlparse, parse_qs

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ)
from buen_rato import servicio                       # noqa: E402
from buen_rato.db import ErrorDB                     # noqa: E402
from buen_rato.usuario import ESTADOS, Resena, ErrorBuenRato  # noqa: E402
import re
from buen_rato.recomendador import Recomendador      # noqa: E402


def _int(v, d=None):
    try: return int(v)
    except (TypeError, ValueError): return d


def _cuenta(ruta, cuerpo, token):
    """H1, H3: cuentas, lista y resenas en Supabase. Cada consulta viaja con el token del usuario (RLS)."""
    b = servicio.base()
    if not b: return 503, {"error": "Base de datos no configurada (modo demo)"}
    cat = servicio.catalogo()
    try:
        if ruta == "registro":
            nombre, correo, pw = (cuerpo.get("nombre") or "").strip(), (cuerpo.get("correo") or "").strip(), cuerpo.get("contrasena") or ""
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo): return 400, {"error": "Correo invalido"}
            if len(pw) < 6: return 400, {"error": "La contrasena debe tener al menos 6 caracteres"}
            r = b.registrar(correo, pw, nombre[:60] or correo)
            if r.get("access_token"): return 200, {"token": r["access_token"], "nombre": nombre or correo}
            return 200, {"mensaje": "Cuenta creada. Revisa tu correo para confirmarla y luego inicia sesion."}
        if ruta == "login":
            try: r = b.entrar((cuerpo.get("correo") or "").strip(), cuerpo.get("contrasena") or "")
            except ErrorDB: return 401, {"error": "Correo o contrasena incorrectos"}
            return 200, {"token": r["access_token"]}
        if not token: return 401, {"error": "Inicia sesion"}
        if ruta == "logout":
            b.salir(token); return 200, {"ok": True}
        uid = b.usuario(token)["id"]
        if ruta == "perfil":
            f = b.leer("perfiles", token, {"id": uid}); return 200, f[0] if f else {}
        if ruta == "preferencias":
            datos = {"generos_favoritos": [str(g)[:30] for g in (cuerpo.get("generos") or [])][:10],
                     "formatos_favoritos": [str(g)[:30] for g in (cuerpo.get("formatos") or [])][:10]}
            b.actualizar("perfiles", token, {"id": uid}, datos); return 200, {"ok": True}
        if ruta == "lista":
            filas = b.leer("mi_lista", token, extra="order=agregado.desc")
            res = {r["contenido_id"]: r for r in b.leer("resenas", token)}
            out = []
            for f in filas:
                t = servicio.resolver(f["contenido_id"])
                if t:
                    r = res.get(t.id_contenido)
                    out.append({**t.to_dict(), "estado": f["estado"],
                                "resena": {"puntuacion": r["puntuacion"], "comentario": r["comentario"]} if r else None})
            return 200, out
        cid = _int(cuerpo.get("contenido_id"))
        if servicio.resolver(cid) is None: return 404, {"error": "Titulo inexistente"}
        if ruta == "lista_agregar":
            b.guardar("mi_lista", token, {"contenido_id": cid}, "user_id,contenido_id")
            return 200, {"ok": True}
        if ruta == "lista_estado":
            if cuerpo.get("estado") not in ESTADOS: return 400, {"error": "Estado invalido"}
            b.actualizar("mi_lista", token, {"contenido_id": cid}, {"estado": cuerpo["estado"]}); return 200, {"ok": True}
        if ruta == "lista_quitar":
            b.borrar("mi_lista", token, {"contenido_id": cid}); return 200, {"ok": True}
        if ruta == "resena":
            p = _int(cuerpo.get("puntuacion"), 0)
            try: Resena._validar(p)
            except ErrorBuenRato as e: return 400, {"error": str(e)}
            b.guardar("resenas", token, {"contenido_id": cid, "puntuacion": p, "comentario": str(cuerpo.get("comentario") or "")[:300]}, "user_id,contenido_id")
            servicio._cache["com"] = 0           # el puntaje de la comunidad se recalcula en la proxima consulta
            return 200, {"ok": True}
        if ruta == "resena_eliminar":
            b.borrar("resenas", token, {"contenido_id": cid}); servicio._cache["com"] = 0; return 200, {"ok": True}
    except ErrorDB as e:
        if e.estado in (401, 403): return 401, {"error": "Sesion vencida: inicia sesion otra vez"}
        return 400, {"error": e.mensaje}
    return 404, {"error": "Ruta inexistente"}


RUTAS_CUENTA = {"registro", "login", "logout", "perfil", "preferencias", "lista", "lista_agregar",
                "lista_estado", "lista_quitar", "resena", "resena_eliminar"}


def despachar(metodo, ruta, q, cuerpo, token=None):
    if ruta in RUTAS_CUENTA:
        return (_cuenta(ruta, cuerpo, token) if (metodo == "POST" or ruta in ("perfil", "lista")) else (405, {"error": "Metodo no permitido"}))
    cat = servicio.catalogo()
    if ruta == "estado":
        return 200, {"ok": True, "apis": getattr(cat, "estado_apis", {}),
                     "ia": "gemini" if os.environ.get("GEMINI_API_KEY") else "simulada",
                     "base": bool(servicio.base())}
    if ruta == "generos":       # chips de genero reales del catalogo
        return 200, cat.generos()[:16]
    if ruta == "catalogo":      # H2: explorar, buscar, filtrar
        servicio.buscar_vivo(q.get("q", "").strip())          # TMDB / Open Library en vivo (si hay red y claves)
        r = cat.buscar(q.get("q", ""), q.get("genero"), _int(q.get("anio")), _int(q.get("puntaje")), q.get("tipo"))
        return 200, [t.to_dict() for t in sorted(r, key=lambda t: -t.puntaje_unificado)]
    if ruta == "top":           # H2: Top 10 por categoria
        return 200, [t.to_dict() for t in cat.top10(q.get("tipo", "pelicula"))]
    if ruta == "titulo":        # H2: ficha con puntaje por fuente
        t = servicio.resolver(_int(q.get("id")))
        if t: servicio.completar_con_omdb(t)                  # suma el puntaje de IMDb al abrir la ficha
        return (200, t.to_dict(True)) if t else (404, {"error": "Titulo inexistente"})
    if ruta == "recomendar":    # H4: por tiempo libre
        rec = Recomendador(cat)
        r = rec.generar_recomendacion(q.get("tiempo", "1 a 2 horas"), q.get("tipo"), q.get("genero"), usuario=servicio.usuario_de_token(token), cantidad=_int(q.get("n"), 12))
        return 200, [t.to_dict() for t in r]
    if ruta == "sorprendeme":   # H4
        t = Recomendador(cat).sorprendeme(q.get("tiempo", "fin de semana"), usuario=servicio.usuario_de_token(token))
        return (200, t.to_dict(True)) if t else (404, {"error": "Nada entra en ese tiempo"})
    if ruta == "chat" and metodo == "POST":   # H5: asistente de IA
        msg = (cuerpo.get("mensaje") or "").strip()
        if not msg or len(msg) > 500: return 400, {"error": "Mensaje vacio o demasiado largo"}
        usuario = servicio.usuario_de_token(token)
        hist = [h for h in (cuerpo.get("historial") or []) if isinstance(h, dict)][-6:]
        try:
            r = servicio.asistente().enviar_mensaje(usuario, msg, hist)
        except Exception:                      # la IA real falla (clave, modelo, cuota): se usa la simulada
            try:
                r = servicio.asistente(simulada=True).enviar_mensaje(usuario, msg, hist)
            except Exception:
                return 502, {"error": "El asistente no esta disponible ahora. Proba de nuevo."}
        return 200, {"aviso": r["aviso"], "texto": r["texto"], "sugerencias": [{**t.to_dict(), "motivo": m} for t, m in r["sugerencias"]]}
    return 404, {"error": "Ruta inexistente"}


def _estatico(path, start_response):
    import mimetypes
    carpeta = os.path.join(RAIZ, "public")
    f = os.path.normpath(os.path.join(carpeta, "index.html" if path in ("", "/") else path.lstrip("/")))
    if not f.startswith(carpeta) or not os.path.isfile(f):
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")]); return [b"No encontrado"]
    start_response("200 OK", [("Content-Type", mimetypes.guess_type(f)[0] or "application/octet-stream")])
    with open(f, "rb") as fh: return [fh.read()]


def app(environ, start_response):
    """Aplicacion WSGI (formato que Vercel detecta). Solo biblioteca estandar."""
    if not environ.get("PATH_INFO", "").startswith("/api"):
        return _estatico(environ.get("PATH_INFO", ""), start_response)
    metodo = environ.get("REQUEST_METHOD", "GET")
    q = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
    ruta = q.get("accion") or environ.get("PATH_INFO", "").rstrip("/").split("/")[-1]
    cuerpo = {}
    if metodo == "POST":
        try:
            n = int(environ.get("CONTENT_LENGTH") or 0)
            cuerpo = json.loads(environ["wsgi.input"].read(min(n, 20000)) or b"{}")
        except (ValueError, KeyError):
            cuerpo = {}
    auth = environ.get("HTTP_AUTHORIZATION", "")
    try:
        codigo, datos = despachar(metodo, ruta, q, cuerpo, auth[7:] if auth.startswith("Bearer ") else None)
    except Exception:                       # nunca mostrar detalles internos al navegador
        codigo, datos = 500, {"error": "Error interno"}
    cuerpo_resp = json.dumps(datos, ensure_ascii=False).encode()
    cache = "s-maxage=300, stale-while-revalidate" if (metodo == "GET" and ruta in ("catalogo", "top", "titulo")) else "no-store"
    estados = {200: "200 OK", 400: "400 Bad Request", 401: "401 Unauthorized", 404: "404 Not Found",
               405: "405 Method Not Allowed", 500: "500 Internal Server Error", 502: "502 Bad Gateway", 503: "503 Service Unavailable"}
    start_response(estados.get(codigo, f"{codigo} Error"),
                   [("Content-Type", "application/json; charset=utf-8"), ("Cache-Control", cache),
                    ("Content-Length", str(len(cuerpo_resp)))])
    return [cuerpo_resp]
