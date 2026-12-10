"""Rutas REST de la API: traduce  VERBO + /recurso/{id}/subrecurso  a la operacion interna.

Recursos:                                      Verbos
  /api/titulos                                 GET  (buscar, filtrar, ordenar, paginar)
  /api/titulos/{id}                            GET  (ficha)
  /api/titulos/{id}/similares                  GET
  /api/titulos/{id}/resena                     PUT (crear o editar) · DELETE
  /api/lista                                   GET · POST {contenido_id}
  /api/lista/{id}                              PATCH {estado} · DELETE
  /api/usuarios                                POST (registro)
  /api/usuarios/me                             GET (perfil) · PATCH (preferencias)
  /api/sesiones                                POST (login) · DELETE (logout)
  /api/recomendaciones                         GET        /api/recomendaciones/sorpresa  GET
  /api/asistente/mensajes                      POST (chat)
Las rutas antiguas (/api/catalogo, /api/lista_quitar...) siguen funcionando como alias.
"""

RECURSOS = {"titulos", "lista", "usuarios", "sesiones", "recomendaciones", "asistente"}


class Traduccion:
    """Resultado: operacion interna lista para `despachar` y el codigo HTTP de exito."""

    def __init__(self, ruta, q=None, cuerpo=None, metodo="GET", exito=200):
        self.ruta, self.q, self.cuerpo, self.metodo, self.exito = ruta, q or {}, cuerpo or {}, metodo, exito


def _id(texto):
    return int(texto) if texto.isdigit() else None


def traducir(metodo, partes, q, cuerpo):
    """Devuelve una Traduccion, o un par (codigo, error) si la URL/verbo no corresponde, o None si no es una ruta REST."""
    if not partes or partes[0] not in RECURSOS:
        return None
    r, n = partes[0], len(partes)
    q, cuerpo = dict(q), dict(cuerpo)

    def metodo_no_permitido(*permitidos):
        return 405, {"error": f"Metodo no permitido. Usa: {', '.join(permitidos)}"}

    if r == "titulos":
        if n == 1:
            return Traduccion("catalogo", q) if metodo == "GET" else metodo_no_permitido("GET")
        ident = _id(partes[1])
        if ident is None: return 404, {"error": "Titulo inexistente"}
        q["id"] = str(ident); cuerpo["contenido_id"] = ident
        if n == 2:
            return Traduccion("titulo", q) if metodo == "GET" else metodo_no_permitido("GET")
        if n == 3 and partes[2] == "similares":
            return Traduccion("similares", q) if metodo == "GET" else metodo_no_permitido("GET")
        if n == 3 and partes[2] == "resena":
            if metodo == "PUT": return Traduccion("resena", q, cuerpo, "POST")
            if metodo == "DELETE": return Traduccion("resena_eliminar", q, cuerpo, "POST", 204)
            return metodo_no_permitido("PUT", "DELETE")
    elif r == "lista":
        if n == 1:
            if metodo == "GET": return Traduccion("lista", q, metodo="GET")
            if metodo == "POST": return Traduccion("lista_agregar", q, cuerpo, "POST", 201)
            return metodo_no_permitido("GET", "POST")
        if n == 2:
            ident = _id(partes[1])
            if ident is None: return 404, {"error": "Titulo inexistente"}
            cuerpo["contenido_id"] = ident
            if metodo == "PATCH": return Traduccion("lista_estado", q, cuerpo, "POST")
            if metodo == "DELETE": return Traduccion("lista_quitar", q, cuerpo, "POST", 204)
            return metodo_no_permitido("PATCH", "DELETE")
    elif r == "usuarios":
        if n == 1:
            return Traduccion("registro", q, cuerpo, "POST", 201) if metodo == "POST" else metodo_no_permitido("POST")
        if n == 2 and partes[1] == "me":
            if metodo == "GET": return Traduccion("perfil", q, metodo="GET")
            if metodo == "PATCH": return Traduccion("preferencias", q, cuerpo, "POST")
            return metodo_no_permitido("GET", "PATCH")
    elif r == "sesiones" and n == 1:
        if metodo == "POST": return Traduccion("login", q, cuerpo, "POST", 201)
        if metodo == "DELETE": return Traduccion("logout", q, cuerpo, "POST", 204)
        return metodo_no_permitido("POST", "DELETE")
    elif r == "recomendaciones":
        if n == 1 and metodo == "GET": return Traduccion("recomendar", q)
        if n == 2 and partes[1] == "sorpresa" and metodo == "GET": return Traduccion("sorprendeme", q)
        if n <= 2: return metodo_no_permitido("GET")
    elif r == "asistente" and n == 2 and partes[1] == "mensajes":
        return Traduccion("chat", q, cuerpo, "POST", 201) if metodo == "POST" else metodo_no_permitido("POST")
    return 404, {"error": "Ruta inexistente"}
