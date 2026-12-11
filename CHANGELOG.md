# Cambios

## [Sin publicar]
### Agregado
- Modo claro, oscuro y automático (botón en el encabezado, se recuerda en el dispositivo).
- Accesibilidad: contraste WCAG AA verificado por tests, navegación por teclado, lector de pantalla (roles, etiquetas, ficha como diálogo con foco atrapado, avisos en vivo), enlace "Saltar al contenido" y respeto de "reducir movimiento".
### Cambiado
- API REST con recursos, verbos (GET, POST, PUT, PATCH, DELETE) y códigos 201/204/405; las rutas antiguas quedan como alias.

## [1.1.0] – 2026-12
### Agregado
- Catálogo de hasta 1530 títulos y filtro por plataforma (dónde verlo, vía TMDB/JustWatch).
- Series por capítulo diario: plan "N cap/día · D días" según el tiempo libre.
- Inicio con estantes, orden, "Ver más", títulos parecidos, favicon y manifest.
- Calidad: ruff, hooks de commit, CI, plantilla de PR, guía de contribución.
### Corregido
- La ficha de libros y cómics devolvía "Título inexistente" cuando otra instancia no los tenía cargados.
- Un 5/5 con un solo voto ya no figura como puntaje 100.

## [1.0.0] – 2026-11
- Primera versión: dominio del modelo, API REST, cuentas y Mi Lista con Supabase, recomendador por tiempo, asistente con Gemini, interfaz móvil oscura.
