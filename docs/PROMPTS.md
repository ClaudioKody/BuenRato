# Cómo trabajamos con IA en Buen Rato

La IA fue una herramienta de apoyo, no la autora: yo definí el problema, el modelo, las reglas y el criterio de aceptación; la IA propuso código y alternativas; yo **revisé, probé y decidí** cada cambio.

## Método (lo que repito en cada pedido)
1. **Contexto**: qué es el proyecto, qué ya existe y qué no se puede tocar (por ejemplo, la documentación entregada y el modelo de clases).
2. **Objetivo medible**: qué tiene que pasar cuando esté terminado ("1000 títulos netos", "30 min = un capítulo por día").
3. **Restricciones**: sin dependencias nuevas, plan gratuito, claves solo en variables de entorno, español rioplatense.
4. **Formato de salida**: commits pequeños, pruebas incluidas, explicación breve de lo que cambió.
5. **Verificación**: pruebas automáticas sin internet, `ruff`, revisión manual en el navegador y `/api/estado` en producción.
6. **Iteración corta**: un pedido = una tarea; si el contexto crece, lo resumo y lo modularizo en vez de repetirlo.

Plantilla base:
```
Rol: sos un desarrollador senior de Python y JavaScript que revisa mi trabajo.
Contexto: [proyecto, archivos relevantes, qué ya funciona].
Tarea: [una sola cosa concreta].
Criterios de aceptación: [lista verificable].
Restricciones: [lo que no se toca / no se agrega].
Entrega: cambios mínimos, pruebas que los cubran y mensaje de commit en formato Conventional Commits.
```

## Prompts por etapa (versión afinada)

### 1. Del modelo al código
> Tengo este modelo de clases (Contenido abstracta con Pelicula, Serie, Libro y Comic; Usuario, Resena, Mi_Lista, Fuente_puntaje, Puntaje_externo, Recomendador y Asistente_IA) y cinco historias de usuario con criterios de aceptación. Codificá el dominio en Python estándar, sin librerías externas, con herencia y polimorfismo en `estimar_tiempo()` y `mostrar_ficha()`. Una clase por responsabilidad, y pruebas unitarias para cada criterio de aceptación.

### 2. Despliegue en Vercel
> Quiero desplegar esta app Python en Vercel sin frameworks. Tengo este error: «[PYTHON_ENTRYPOINT_NOT_FOUND]…». Explicame la causa, qué formato espera `tool.vercel.entrypoint` y dejá el proyecto con una app WSGI en `index.py` y un `pyproject.toml` mínimo. No agregues archivos que no hagan falta.

### 3. APIs y claves
> Necesito conectar TMDB, OMDb, Open Library, Google Books y Gemini. Para cada una decime: qué dato me da, cómo se pide la clave, qué límite gratuito tiene y en qué pantalla se usa. Las claves van solo en variables de entorno. Si una API falla, la app tiene que seguir funcionando.

### 4. Depuración con evidencia (login que no funcionaba)
> El registro devuelve 400 y el login 401 en producción, pero local funciona. Agregá una ruta de diagnóstico que no muestre claves y que informe: si el proveedor de email está habilitado, si exige confirmar el correo y si las tablas responden. Después hacé que la app muestre el mensaje real de Supabase en español. No cambies la lógica de autenticación hasta conocer la causa.

### 5. Escala del catálogo
> El catálogo tiene 124 títulos y quiero 1000 netos (sin repetidos) entre películas, series, libros y cómics. Diseñá la carga para que sea paralela, tolere fallos de una fuente, tenga cupos por formato y mantenga ids estables. Verificá el conteo con `/api/estado`.

### 6. Regla de negocio nueva sin romper el modelo
> Si el usuario tiene media hora al día, una serie tiene que poder recomendarse por capítulo: «1 capítulo por día, N días». Agregá el comportamiento en `Serie` (método `cabe_en` y `plan`) sin tocar el Recomendador ni el diagrama de clases, y probalo con casos de 22, 45 y 60 minutos.

### 7. Refinar la interfaz
> Mejorá la interfaz móvil con estantes en el inicio, orden, paginación y fichas con "parecidos". Mantené JavaScript puro, accesible y con `esc()` en todo texto externo. Revisá en 390×844 px y en escritorio.

### 8. Calidad y ahorro de código
> Revisá el repositorio y encontrá código duplicado, funciones sin uso e imports sobrantes. Resumilo sin cambiar el comportamiento; después de cada cambio corré las pruebas. Agregá `ruff`, un hook que valide los commits y un workflow de CI que repita los controles.

### 9. Prompt del producto (el que usa el asistente dentro de la app)
Está en `buen_rato/apis.py` (`IAGemini.responder`). Sus reglas:
- Recomendar **solo** títulos de la lista de candidatos; nunca inventar.
- Hasta 3 sugerencias, con una frase de por qué encajan; variar formatos si el pedido es abierto.
- Entender estado de ánimo, compañía, tiempo, género y "parecido a X".
- Si el usuario tiene poco tiempo, proponer una serie de un capítulo por día e indicar los días.
- Si solo conversa, no recomendar; si es ambiguo, una pregunta corta y aun así 1 o 2 opciones.
- Responder **solo JSON** (`respuesta`, `ids`, `motivo`, `chips`) para poder validarlo.

El código valida cada id contra el catálogo, y si Gemini falla o se queda sin cuota entra `IASimulada`.

## Problemas reales y cómo se resolvieron
| Problema | Causa | Solución |
|---|---|---|
| Vercel: «no se encontró punto de entrada» | Falta de una app WSGI y entrypoint con formato `modulo:objeto` | `index.py` con `app` y `entrypoint = "index:app"` |
| Registro y login fallaban solo en producción | Proveedor Email desactivado y tablas sin permisos | Ruta `/api/diagnostico`, mensajes reales de Supabase y SQL de permisos |
| El chat recomendaba siempre lo mismo | El contexto no excluía lo ya sugerido y no variaba candidatos | Historial con ids, exclusión de repetidos y muestreo aleatorio |
| Pocos cómics (2) | Open Library casi no tiene datos de historietas | Sumar Google Books con consultas de cómics |
| «Título inexistente» al abrir una ficha | Cada instancia *serverless* tiene su propio catálogo en memoria | `resolver()` recupera el título desde su fuente con su id estable |
| Libros con puntaje 100 | Un 5/5 con un solo voto | Se acerca al promedio según la cantidad de votos |
| Pruebas lentas | Los tests pegaban a la red real | `BUEN_RATO_OFFLINE=1` y datos simulados |

## Criterio al usar IA (lo que me pidieron explicar)
- **¿Cómo sé qué problemas puede resolver?** Los que puedo describir con entradas y salidas verificables. Si no puedo escribir la prueba, todavía no entiendo el problema.
- **Autocompletado vs. entender**: acepto una sugerencia solo si puedo explicar cada línea y la cubro con una prueba.
- **Código de más**: la IA tiende a generar de más; después de que funciona, resumo y reviso que las pruebas sigan en verde.
- **Perder contexto**: tareas chicas, el estado en el repositorio (no en la charla) y commits pequeños que cuentan la historia.
- **Reglas que se ejecutan**: lo importante no queda en una lista de buenas intenciones; lo hace cumplir un hook y el CI.
