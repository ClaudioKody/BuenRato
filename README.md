# Buen Rato – prototipo (Modelado de Software)

Dominio en Python (carpeta `buen_rato/`), API (`index.py`) y app web móvil (`public/index.html`).
Sin dependencias externas (app WSGI en `index.py`, entrada declarada en `pyproject.toml`).

> **Claves y conexiones paso a paso: ver `GUIA_CLAVES.md`.**

## Probar en tu computadora
```
python3 -m unittest discover -s tests     # 23 pruebas
python3 local.py                          # http://localhost:8000
```

## Desplegar en Vercel
1. Subir esta carpeta a un repositorio de GitHub (el `.gitignore` ya excluye `.env`).
2. En vercel.com → *Add New Project* → importar el repositorio. No hace falta configurar nada más (`vercel.json` ya está).
3. *Settings → Environment Variables*: cargar `TMDB_API_KEY`, `OMDB_API_KEY`, `GEMINI_API_KEY` (y `BUEN_RATO_CONTACTO`). Redeploy.
4. Verificar en `https://TU-APP.vercel.app/api/estado`.

Las claves viven solo en Vercel: nunca van en el código ni en el navegador.

## Qué API usa cada pantalla
| Pantalla (historia) | Ruta propia | API externa | Clave |
|---|---|---|---|
| Explorar, filtros, Top 10, ficha (H2) | `/api/catalogo`, `/api/top`, `/api/titulo` | TMDB + OMDb (puntajes, al armar el catálogo) | `TMDB_API_KEY`, `OMDB_API_KEY` |
| Mi mejor momento / tiempo libre (H4) | `/api/recomendar`, `/api/sorprendeme` | usa el catálogo ya armado | – |
| Asistente (H5) | `POST /api/chat` | Gemini | `GEMINI_API_KEY` |
| Cuenta, preferencias, Mi Lista y reseñas (H1, H3) | `/api/registro`, `/api/login`, `/api/perfil`, `/api/preferencias`, `/api/lista*`, `/api/resena*` | **Supabase** (Auth + Postgres) | `SUPABASE_URL`, `SUPABASE_ANON_KEY` |

Sin claves todo funciona con datos de ejemplo (`/api/estado` lo indica).

## Base de datos (Supabase)
1. Crear cuenta y un proyecto en supabase.com.
2. *SQL Editor* → pegar todo `supabase/schema.sql` → *Run* (crea tablas, seguridad por usuario y el resumen de reseñas).
3. *Project Settings → API Keys*: copiar `Project URL` y la `Publishable key` a las variables de Vercel (`SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`). **No usar la `secret`/`service_role`.**
4. *Authentication → Providers → Email*: para la demo conviene desactivar *Confirm email*; si queda activado, el registro pide confirmar el correo antes de ingresar.
5. Redeploy y verificar `/api/estado` (debe decir `"base": true`).

Seguridad: la API usa solo la clave anónima y reenvía el token de cada usuario; las políticas RLS impiden que alguien lea o modifique listas y reseñas ajenas. Las contraseñas las guarda Supabase Auth (nunca esta app).

## Limitaciones conocidas (próximos pasos)
- Libros y cómics usan datos de ejemplo; `FuenteOpenLibrary`, `FuenteGoogleBooks` y `FuenteAniList` ya están en `apis.py` pero falta cargar los identificadores de cada título.
- Licencias: TMDB y OMDb son gratis solo para uso no comercial; TMDB exige logo y aviso de atribución.
x
