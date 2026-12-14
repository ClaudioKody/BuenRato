"""Aplicacion WSGI de Buen Rato (Vercel detecta `app` en index.py). Rutas: /api/<accion>; el resto sirve /public."""
import json
import os
import sys
from urllib.parse import parse_qs

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ)
from buen_rato import rest, servicio
from buen_rato.db import ErrorDB
from buen_rato.usuario import ESTADOS, Resena, ErrorBuenRato
import re
import traceback
from buen_rato.recomendador import Recomendador
from buen_rato.contenido import norm as norm_


def _int(v, d=None):
    try: return int(v)
    except (TypeError, ValueError): return d


def _log(*a):
    print("[buen_rato]", *a, file=sys.stderr, flush=True)       # aparece en Vercel > Logs


def _explicar(e, accion):
    """Traduce el error de Supabase a algo que el usuario pueda resolver."""
    m = (e.mensaje or "").lower(); c = (e.codigo or "")
    if "already" in m or c == "user_already_exists": return 400, "Ese correo ya está registrado. Probá ingresar."
    if "rate limit" in m or c in ("over_email_send_rate_limit", "over_request_rate_limit") or e.estado == 429:
        return 429, "Demasiados intentos seguidos. Esperá unos minutos (o desactivá «Confirm email» en Supabase)."
    if "not confirmed" in m or c == "email_not_confirmed":
        return 401, "Tenés que confirmar tu correo (revisá tu bandeja de entrada y spam)."
    if "invalid login" in m or c == "invalid_credentials": return 401, "Correo o contraseña incorrectos."
    if "database error" in m: return 500, "La base no está lista: falta ejecutar schema.sql en Supabase."
    if "signups not allowed" in m or "signup is disabled" in m or c == "signup_disabled":
        return 403, "El registro está desactivado en Supabase (Authentication > Sign In / Providers > Email)."
    if "password" in m: return 400, "La contraseña no es válida: usá al menos 6 caracteres."
    if "email" in m and ("invalid" in m or "valid" in m): return 400, "Ese correo no es válido."
    if accion == "login": return 401, "Correo o contraseña incorrectos."
    return (e.estado if e.estado in (400, 401, 403, 404, 422) else 400), (e.mensaje or "No se pudo completar la operación")[:200]


def _cuenta(ruta, cuerpo, token):
    """H1, H3: cuentas, lista y resenas en Supabase. Cada consulta viaja con el token del usuario (RLS)."""
    b = servicio.base()
    if not b: return 503, {"error": "Base de datos no configurada (modo demo)"}
    try:
        if ruta == "registro":
            nombre, correo, pw = (cuerpo.get("nombre") or "").strip(), (cuerpo.get("correo") or "").strip(), cuerpo.get("contrasena") or ""
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo): return 400, {"error": "Correo invalido"}
            if len(pw) < 6: return 400, {"error": "La contrasena debe tener al menos 6 caracteres"}
            r = b.registrar(correo, pw, nombre[:60] or correo)
            if r.get("access_token"): return 200, {"token": r["access_token"], "nombre": nombre or correo}
            return 200, {"mensaje": "Cuenta creada. Revisa tu correo para confirmarla y luego inicia sesion."}
        if ruta == "login":
            r = b.entrar((cuerpo.get("correo") or "").strip(), cuerpo.get("contrasena") or "")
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
        _log("supabase", ruta, e.estado, e.codigo, e.mensaje)
        if ruta not in ("registro", "login") and e.estado in (401, 403):
            return 401, {"error": "Sesión vencida: iniciá sesión otra vez"}
        cod, msg = _explicar(e, ruta)
        return cod, {"error": msg}
    return 404, {"error": "Ruta inexistente"}


RUTAS_CUENTA = {"registro", "login", "logout", "perfil", "preferencias", "lista", "lista_agregar",
                "lista_estado", "lista_quitar", "resena", "resena_eliminar"}


ORDENES = {"puntaje": lambda t: -t.puntaje_unificado, "anio": lambda t: -t.anio,
           "tiempo": lambda t: t.estimar_tiempo(), "titulo": lambda t: t.titulo.lower()}


def _minutos(q):
    """Minutos pedidos: numero (?minutos=30) o nombre del selector (?tiempo=30 min)."""
    from buen_rato.recomendador import TIEMPOS
    m = _int(q.get("minutos"))
    return m or TIEMPOS.get(q.get("tiempo", ""))


def despachar(metodo, ruta, q, cuerpo, token=None):
    if ruta in RUTAS_CUENTA:
        return (_cuenta(ruta, cuerpo, token) if (metodo == "POST" or ruta in ("perfil", "lista")) else (405, {"error": "Metodo no permitido"}))
    cat = servicio.catalogo()
    if ruta == "diagnostico":   # revisa la conexion con Supabase (sin mostrar claves)
        b = servicio.base()
        if not b: return 200, {"base": False, "problema": "Faltan SUPABASE_URL o la clave publica en Vercel"}
        out = {"base": True}
        try:
            a = b.ajustes_auth()
            out.update(registro_habilitado=not a.get("disable_signup", False),
                       correo_habilitado=(a.get("external") or {}).get("email", True),
                       confirmar_correo=not a.get("mailer_autoconfirm", False))
        except Exception as e:
            out["auth"] = f"no responde: {getattr(e, 'mensaje', e)}"
        for t in ("perfiles", "mi_lista", "resenas", "resumen_resenas"):
            e = b.tabla_ok(t)
            # un visitante (sin sesion) NO debe poder leer las tablas privadas: "permission denied" es lo correcto
            out[t] = "ok" if e is None else ("protegida (correcto)" if "42501" in e and t != "resumen_resenas" else e)
        return 200, out
    if ruta == "estado":
        return 200, {"ok": True, "apis": getattr(cat, "estado_apis", {}),
                     "ia": "gemini" if os.environ.get("GEMINI_API_KEY") else "simulada",
                     "base": bool(servicio.base())}
    if ruta == "generos":       # chips de genero reales del catalogo
        return 200, cat.generos()[:24]
    if ruta == "plataformas":   # plataformas de streaming con mas titulos (para filtrar)
        return 200, cat.plataformas()[:14]
    if ruta == "catalogo":      # H2: explorar, buscar, filtrar
        servicio.buscar_vivo(q.get("q", "").strip())          # TMDB / Open Library en vivo (si hay red y claves)
        r = cat.buscar(q.get("q", ""), q.get("genero"), _int(q.get("anio")), _int(q.get("puntaje")), q.get("tipo"), q.get("plataforma"))
        r = sorted(r, key=ORDENES.get(q.get("orden"), ORDENES["puntaje"]))
        desde, limite = max(0, _int(q.get("desde"), 0)), min(60, max(1, _int(q.get("limite"), 24)))
        return 200, {"total": len(r), "items": [t.to_dict() for t in r[desde:desde + limite]]}
    if ruta == "inicio":        # estantes de la pantalla principal
        import random
        etiquetas = {"pelicula": "Películas mejor puntuadas", "serie": "Series para maratonear", "libro": "Libros para leer", "comic": "Cómics y novelas gráficas"}
        estantes = [{"clave": k, "titulo": v, "items": [t.to_dict() for t in cat.top10(k)]} for k, v in etiquetas.items()]
        hoy = [t for t in cat.titulos if t.puntaje_unificado >= 75]
        sorpresa = random.sample(hoy, min(10, len(hoy)))
        estantes.insert(0, {"clave": "azar", "titulo": "Para descubrir hoy", "items": [t.to_dict() for t in sorpresa]})
        cortas = [t for t in cat.titulos if t.tipo == "serie" and t.cabe_en(30) and t.puntaje_unificado >= 75]
        cortas = random.sample(cortas, min(10, len(cortas)))
        if cortas:
            estantes.insert(1, {"clave": "cap", "titulo": "Un capítulo por día (30 min)", "items": [t.to_dict(minutos=30) for t in cortas]})
        return 200, {"total": len(cat.titulos), "estantes": [e for e in estantes if e["items"]]}
    if ruta == "similares":
        t = servicio.resolver(_int(q.get("id")))
        if not t: return 404, {"error": "Titulo inexistente"}
        mios = {norm_(g) for g in t.todos_generos}
        punt = lambda x: (len(mios & {norm_(g) for g in x.todos_generos}), x.tipo == t.tipo, x.puntaje_unificado)
        r = [x for x in cat.titulos if x.id_contenido != t.id_contenido and mios & {norm_(g) for g in x.todos_generos}]
        r.sort(key=punt, reverse=True)
        return 200, [x.to_dict() for x in r[:10]]
    if ruta == "top":           # H2: Top 10 por categoria
        return 200, [t.to_dict() for t in cat.top10(q.get("tipo", "pelicula"))]
    if ruta == "titulo":        # H2: ficha con puntaje por fuente
        t = servicio.resolver(_int(q.get("id")), q.get("t"))
        if t: servicio.completar_con_omdb(t)                  # suma el puntaje de IMDb al abrir la ficha
        return (200, t.to_dict(True)) if t else (404, {"error": "No pudimos cargar esa ficha. Probá de nuevo en unos segundos."})
    if ruta == "recomendar":    # H4: por tiempo libre
        rec = Recomendador(cat)
        r = rec.generar_recomendacion(_minutos(q) or "1 a 2 horas", q.get("tipo"), q.get("genero"), usuario=servicio.usuario_de_token(token), cantidad=_int(q.get("n"), 12))
        mins = _minutos(q)
        return 200, [t.to_dict(minutos=mins) for t in r]
    if ruta == "sorprendeme":   # H4
        t = Recomendador(cat).sorprendeme(_minutos(q) or "fin de semana", usuario=servicio.usuario_de_token(token))
        return (200, t.to_dict(True, minutos=_minutos(q))) if t else (404, {"error": "Nada entra en ese tiempo"})
    if ruta == "chat" and metodo == "POST":   # H5: asistente de IA
        msg = (cuerpo.get("mensaje") or "").strip()
        if not msg or len(msg) > 500: return 400, {"error": "Mensaje vacio o demasiado largo"}
        usuario = servicio.usuario_de_token(token)
        hist = [{"rol": str(h.get("rol", ""))[:12], "texto": str(h.get("texto", ""))[:400],
                 "ids": [i for i in (h.get("ids") or []) if isinstance(i, int)][:5]}
                for h in (cuerpo.get("historial") or []) if isinstance(h, dict)][-10:]
        try:
            r = servicio.asistente().enviar_mensaje(usuario, msg, hist)
        except Exception:                      # la IA real falla (clave, modelo, cuota): se usa la simulada
            try:
                r = servicio.asistente(simulada=True).enviar_mensaje(usuario, msg, hist)
            except Exception:
                return 502, {"error": "El asistente no esta disponible ahora. Proba de nuevo."}
        return 200, {"aviso": r["aviso"], "texto": r["texto"], "chips": r["chips"], "minutos": r.get("minutos"),
                     "sugerencias": [{**t.to_dict(minutos=r.get("minutos")), "motivo": m} for t, m in r["sugerencias"]]}
    return 404, {"error": "Ruta inexistente"}


def _estatico(path, start_response):
    import mimetypes
    carpeta = os.path.join(RAIZ, "public")
    if path == "/favicon.ico": path = "/favicon.svg"
    f = os.path.normpath(os.path.join(carpeta, "index.html" if path in ("", "/") else path.lstrip("/")))
    if not f.startswith(carpeta) or not os.path.isfile(f):
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"), *SEGURIDAD]); return [b"No encontrado"]
    tipo = {".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}.get(os.path.splitext(f)[1]) or mimetypes.guess_type(f)[0] or "application/octet-stream"
    start_response("200 OK", [("Content-Type", tipo), ("Cache-Control", "public, max-age=86400" if not f.endswith(".html") else "no-cache"), *SEGURIDAD])
    with open(f, "rb") as fh: return [fh.read()]


def _leer_cuerpo(environ):
    try:
        n = int(environ.get("CONTENT_LENGTH") or 0)
        return json.loads(environ["wsgi.input"].read(min(n, 20000)) or b"{}")
    except (ValueError, KeyError):
        return {}


SEGURIDAD = [("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "strict-origin-when-cross-origin"),
             ("Permissions-Policy", "camera=(), microphone=(), geolocation=()")]

ESTADOS_HTTP = {200: "200 OK", 201: "201 Created", 204: "204 No Content", 400: "400 Bad Request", 401: "401 Unauthorized",
                403: "403 Forbidden", 404: "404 Not Found", 405: "405 Method Not Allowed", 422: "422 Unprocessable Entity",
                429: "429 Too Many Requests", 500: "500 Internal Server Error", 502: "502 Bad Gateway", 503: "503 Service Unavailable"}


def app(environ, start_response):
    """Aplicacion WSGI (formato que Vercel detecta). Solo biblioteca estandar."""
    path = environ.get("PATH_INFO", "")
    if not path.startswith("/api"):
        return _estatico(path, start_response)
    metodo = environ.get("REQUEST_METHOD", "GET")
    q = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
    partes = [p for p in path.split("/")[2:] if p]
    cuerpo = _leer_cuerpo(environ) if metodo in ("POST", "PUT", "PATCH", "DELETE") else {}
    auth = environ.get("HTTP_AUTHORIZATION", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    ruta, exito = q.get("accion") or (partes[-1] if partes else ""), 200      # rutas antiguas: /api/<operacion>
    t = rest.traducir(metodo, partes, q, cuerpo)
    if isinstance(t, tuple):
        codigo, datos = t
    else:
        if t:
            ruta, q, cuerpo, metodo, exito = t.ruta, t.q, t.cuerpo, t.metodo, t.exito
        try:
            codigo, datos = despachar(metodo, ruta, q, cuerpo, token)
        except Exception:                   # nunca mostrar detalles internos al navegador
            _log("error interno en", ruta, traceback.format_exc())
            codigo, datos = 500, {"error": "Error interno"}
        if codigo == 200: codigo = exito
    cache = "s-maxage=300, stale-while-revalidate" if (metodo == "GET" and ruta in ("catalogo", "top", "titulo")) else "no-store"
    cuerpo_resp = b"" if codigo == 204 else json.dumps(datos, ensure_ascii=False).encode()
    cabeceras = [("Content-Type", "application/json; charset=utf-8"), ("Cache-Control", cache), ("Content-Length", str(len(cuerpo_resp))), *SEGURIDAD]
    start_response(ESTADOS_HTTP.get(codigo, f"{codigo} Error"), cabeceras)
    return [cuerpo_resp]
