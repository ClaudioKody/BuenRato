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
Las URLs nombran **recursos** (sustantivos) y el **verbo HTTP** dice la acción. La traducción está en `buen_rato/rest.py`.

| Verbo | Ruta | Qué hace | Éxito | Historia |
|---|---|---|---|---|
| GET | `/titulos?q&tipo&genero&plataforma&orden&desde&limite` | Busca, filtra, ordena y pagina | 200 | H2 |
| GET | `/titulos/{id}` | Ficha con puntaje por fuente y dónde verlo | 200 | H2 |
| GET | `/titulos/{id}/similares` | Títulos parecidos | 200 | H2 |
| PUT | `/titulos/{id}/resena` | Crear o editar mi reseña | 200 | H3 |
| DELETE | `/titulos/{id}/resena` | Eliminar mi reseña | 204 | H3 |
| GET | `/lista` | Mi Lista | 200 | H3 |
| POST | `/lista` `{contenido_id}` | Agregar a Mi Lista | 201 | H3 |
| PATCH | `/lista/{id}` `{estado}` | Cambiar el estado | 200 | H3 |
| DELETE | `/lista/{id}` | Quitar de Mi Lista | 204 | H3 |
| POST | `/usuarios` | Registrarse | 201 | H1 |
| GET / PATCH | `/usuarios/me` | Ver perfil / guardar preferencias | 200 | H1 |
| POST / DELETE | `/sesiones` | Iniciar / cerrar sesión | 201 / 204 | H1 |
| GET | `/recomendaciones?tiempo&tipo&genero` | Recomendación por tiempo libre | 200 | H4 |
| GET | `/recomendaciones/sorpresa` | «Sorprendeme» | 200 | H4 |
| POST | `/asistente/mensajes` | Conversar con la IA | 201 | H5 |
| GET | `/inicio` · `/generos` · `/plataformas` · `/estado` · `/diagnostico` | Estantes, filtros y salud del sistema | 200 | – |

Principios REST aplicados:
- **Recursos y verbos**: `DELETE /lista/42` en lugar de `POST /lista_quitar`.
- **Sin estado**: el token viaja en cada pedido (`Authorization: Bearer ...`).
- **Códigos HTTP con significado**: 200 éxito, 201 creado, 204 sin contenido, 400 pedido inválido, 401 sin sesión, 404 no existe, 405 verbo no permitido (la respuesta indica cuáles sí), 429, 500.
- **Caché** en los GET públicos.
- Las rutas antiguas (`/catalogo`, `/lista_quitar`…) siguen funcionando como alias para no romper clientes viejos.

## Flujo de un pedido
```mermaid
sequenceDiagram
  participant N as Navegador
  participant A as index.py
  participant S as servicio.py
  participant F as TMDB / OL / GB
  N->>A: GET /api/titulos/1200081632?t=Dune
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

## Tema y accesibilidad
- **Tema:** variables CSS en `:root` (oscuro), `[data-tema="claro"]` y `prefers-color-scheme` para el modo automático; la elección se guarda en `localStorage`.
- **Contraste:** `tests/test_accesibilidad.py` calcula la razón de contraste WCAG de los pares de variables (texto ≥ 4,5:1; controles ≥ 3:1) en ambos temas.
- **Lector de pantalla y teclado:** tarjetas como `role="button"` con etiqueta completa, ficha `role="dialog"` con foco atrapado y fondo `inert`, regiones `aria-live` para avisos y chat, botones con `aria-pressed`, foco visible y `prefers-reduced-motion`.

## Seguridad
- Las claves viven solo en variables de entorno de Vercel; nunca en el código ni en el navegador.
- El servidor usa la clave pública de Supabase y reenvía el token del usuario: las políticas RLS impiden leer o modificar datos ajenos.
- La IA no recibe datos personales y se valida cada id que sugiere.
- El HTML se escapa antes de mostrarse (`esc()`) para evitar inyección de scripts (XSS).
