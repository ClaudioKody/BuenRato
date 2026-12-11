# 😊 Buen Rato

[![CI](https://github.com/ClaudioKody/BuenRato/actions/workflows/ci.yml/badge.svg)](https://github.com/ClaudioKody/BuenRato/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue) ![Tests](https://img.shields.io/badge/tests-62%20passing-brightgreen) ![Deploy](https://img.shields.io/badge/deploy-Vercel-black) ![Commits](https://img.shields.io/badge/commits-conventional-yellow)

**Guía de películas, series, libros y cómics según el tiempo libre que tengas.**
Unifica los puntajes de varias fuentes en un único *Puntaje Buen Rato* (0–100), recomienda por tiempo disponible
(¡una serie entra si cabe **un capítulo por día**!), muestra dónde verla y tiene un asistente de IA que solo sugiere títulos reales.

🔗 **En vivo:** https://buenratoo.vercel.app · Trabajo de *Modelado de Software* (IES 9-023) y eje de *Programación 2*.

## Qué hace
| Función | Detalle |
|---|---|
| Catálogo | Hasta 1530 títulos en vivo (TMDB, Open Library, Google Books), sin repetidos, con cupos por formato |
| Puntaje unificado | Promedio ponderado de fuentes normalizadas a 0–100 + reseñas de la comunidad; con pocos votos se acerca al promedio |
| Tiempo libre | Filtra por 30 min / 1–2 h / fin de semana. Series: plan "1 cap/día · N días" |
| Dónde verlo | Plataformas en Argentina (JustWatch vía TMDB) y filtro por plataforma |
| Cuenta y Mi Lista | Supabase Auth + Postgres con seguridad por filas (RLS) |
| Asistente IA | Gemini elige entre candidatos reales; el sistema valida los ids; si falla, asistente local |

## Arquitectura en un vistazo
```mermaid
flowchart LR
  U[Navegador<br/>public/index.html] -->|fetch /api/*| API[index.py<br/>API REST WSGI]
  API --> S[servicio.py<br/>catálogo en memoria + caché]
  S --> D[buen_rato/<br/>dominio: Contenido, Recomendador, Asistente_IA]
  S -->|HTTP| X[(TMDB · OMDb · Open Library · Google Books)]
  API -->|token del usuario| DB[(Supabase<br/>Auth + Postgres + RLS)]
  D -->|candidatos reales| IA[Gemini]
```
Más detalle en [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md).

## Estructura de carpetas
```
buenrato/
├── index.py              # API REST (WSGI): rutas /api/* y archivos estáticos
├── buen_rato/            # dominio y servicios (sin frameworks)
│   ├── contenido.py      #   Contenido (abstracta) → Pelicula, Serie, Libro, Comic
│   ├── recomendador.py   #   Recomendador, Asistente_IA, IASimulada
│   ├── catalogo.py       #   Catalogo, cupos, búsqueda y filtros
│   ├── puntajes.py       #   Fuente_puntaje, Puntaje_externo
│   ├── usuario.py        #   Usuario, Resena, Mi_Lista
│   ├── fuentes_vivas.py  #   carga desde TMDB / Open Library / Google Books
│   ├── apis.py           #   clientes HTTP e IAGemini
│   ├── db.py             #   cliente Supabase (REST)
│   └── servicio.py       #   orquesta catálogo, caché y recuperación por id
├── public/               # frontend (HTML + JS sin framework), favicon, manifest
├── supabase/             # schema.sql con tablas y políticas RLS
├── tests/                # 62 pruebas, todas sin internet
├── scripts/              # revisar_commit.py, instalar_hooks.sh
├── docs/                 # arquitectura y prompts
└── .github/workflows/    # CI (ruff + pruebas + sintaxis JS + commits)
```

## Probarlo en tu computadora
```bash
make hooks     # una vez: activa los controles de commit
make check     # ruff + pruebas
make run       # http://localhost:8000 en modo demo (sin claves)
```
Las claves (TMDB, OMDb, Gemini, Supabase) se cargan como variables de entorno: ver [`GUIA_CLAVES.md`](GUIA_CLAVES.md) y `.env.example`.

## Flujo de trabajo (Git Flow)
`main` (producción, se despliega sola en Vercel) ← `develop` ← `feature/*`, `fix/*`, `docs/*`.
Commits en formato *Conventional Commits* (`feat`, `fix`, `docs`…), validados por un hook y por el CI. Ver [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Decisiones de diseño
- **Sin frameworks ni dependencias**: Python estándar y JavaScript puro; el despliegue es trivial y todo se puede leer.
- **Ids estables** (offset por formato + id de la fuente): Mi Lista y reseñas siguen válidas entre despliegues.
- **La IA nunca inventa**: recibe candidatos filtrados por el Recomendador y su respuesta se valida contra el catálogo.
- **Seguridad**: claves solo en variables de entorno, el servidor usa la clave pública de Supabase y reenvía el token del usuario; RLS aísla los datos.
- **Resiliencia**: cada instancia serverless tiene su propio catálogo en memoria, por eso una ficha se recupera desde su fuente si no está cargada.

## Limitaciones y próximos pasos
Caché persistente (hoy en memoria), límite de IA por usuario, cobro real del plan Premium, app nativa, AniList para manga.

*Datos de películas y series: TMDB. Disponibilidad en plataformas: JustWatch. Libros: Open Library y Google Books.*
