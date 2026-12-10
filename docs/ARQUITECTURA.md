# Arquitectura de Buen Rato

## Capas
| Capa | Archivos | Responsabilidad |
|---|---|---|
| Presentación | `public/index.html` | Interfaz móvil. JavaScript puro que llama a `/api/*` y dibuja con plantillas (`innerHTML`) |
| API REST | `index.py` | Enrutamiento, validación de entrada, errores en español, caché HTTP |
| Servicio | `buen_rato/servicio.py` | Arma y cachea el catálogo, recupera títulos por id, conecta con la base y la IA |
| Dominio | `contenido.py`, `recomendador.py`, `catalogo.py`, `usuario.py`, `puntajes.py` | Reglas del negocio (el modelo de clases del documento) |
| Infraestructura | `apis.py`, `fuentes_vivas.py`, `db.py` | Clientes HTTP de TMDB, OMDb, Open Library, Google Books, Gemini y Supabase |

Regla de dependencias: la presentación solo conoce la API; la API solo conoce el servicio; el dominio **no conoce** ni la web ni las APIs.

## API REST
Todas las rutas cuelgan de `/api/` y devuelven JSON. Los errores usan un código HTTP y `{"error": "mensaje"}`.

| Método | Ruta | Qué hace | Historia |
|---|---|---|---|
| GET | `/catalogo?q&tipo&genero&plataforma&orden&desde&limite` | Busca, filtra, ordena y pagina | H2 |
| GET | `/titulo?id&t` | Ficha con puntaje por fuente y dónde verlo | H2 |
| GET | `/top?tipo` · `/inicio` · `/similares?id` | Top 10, estantes y parecidos | H2 |
| GET | `/generos` · `/plataformas` | Opciones de filtro | H2 |
| GET | `/recomendar?tiempo` · `/sorprendeme` | Recomendación por tiempo libre | H4 |
| POST | `/chat` | Asistente de IA | H5 |
| POST | `/registro` · `/login` · `/logout` | Cuenta | H1 |
| GET/POST | `/perfil` · `/preferencias` | Datos y gustos | H1 |
| GET/POST | `/lista` · `/lista_agregar` · `/lista_estado` · `/lista_quitar` | Mi Lista (ABM) | H3 |
| POST | `/resena` · `/resena_eliminar` | Reseñas (ABM) | H3 |
| GET | `/estado` · `/diagnostico` | Salud de las APIs y la base (sin mostrar claves) | – |

Principios REST aplicados: URLs que nombran recursos, verbos HTTP con sentido (GET lee, POST modifica), respuestas sin estado (el token viaja en cada pedido), códigos HTTP (200, 400, 401, 404, 429, 503) y caché en los GET públicos.

## Flujo de un pedido
```mermaid
sequenceDiagram
  participant N as Navegador
  participant A as index.py
  participant S as servicio.py
  participant F as TMDB / OL / GB
  N->>A: GET /api/titulo?id=1200081632&t=Dune
  A->>S: resolver(id, titulo)
  alt está en el catálogo de esta instancia
    S-->>A: Contenido
  else no está (otra instancia o carga parcial)
    S->>F: busca por id estable / título
    F-->>S: datos
    S-->>A: Contenido recuperado
  end
  A-->>N: 200 {ficha, puntaje, dónde verlo}
```

## Puntaje unificado
`puntaje = Σ(valor_normalizado × peso_fuente) / Σ pesos`, donde cada fuente pasa a escala 0–100 y suma las reseñas de la comunidad (peso 0,5 + 0,1 por reseña, hasta 1,0).
Para fuentes con pocos votos: `valor' = (n·valor + 15·70) / (n + 15)`, así un 5/5 de un solo voto no llega a 100.

## Catálogo y caché
- Carga en paralelo (`ThreadPoolExecutor`) con presupuesto de 9 s en el arranque; lo que llega tarde se fusiona después.
- Cupos por formato (700 películas, 500 series, 200 libros, 130 cómics) y deduplicación por id y por título.
- Ids estables: `offset del formato + id de la fuente`, para que Mi Lista y las reseñas sigan siendo válidas.
- Vercel es *serverless*: cada instancia tiene su propia memoria. Por eso `resolver()` recupera desde la fuente lo que no encuentra.

## DOM y DOM virtual (pregunta frecuente)
- **DOM**: el árbol de objetos que el navegador crea a partir del HTML. JavaScript lo modifica (`getElementById`, `innerHTML`, `addEventListener`) y el navegador vuelve a dibujar.
- **DOM virtual**: una copia liviana en memoria que usan librerías como React. Al cambiar el estado, se compara la copia nueva con la anterior (*diffing*) y solo se aplican al DOM real las diferencias.
- **En Buen Rato** se usa DOM directo con plantillas de texto: es simple y suficiente para esta escala. Con interfaces muy dinámicas, con mucho estado compartido, un framework con DOM virtual evitaría repintar de más.

## Seguridad
- Las claves viven solo en variables de entorno de Vercel; nunca en el código ni en el navegador.
- El servidor usa la clave pública de Supabase y reenvía el token del usuario: las políticas RLS impiden leer o modificar datos ajenos.
- La IA no recibe datos personales y se valida cada id que sugiere.
- El HTML se escapa antes de mostrarse (`esc()`) para evitar inyección de scripts (XSS).
