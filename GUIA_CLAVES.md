# Guía paso a paso: claves y conexión (Buen Rato)

## 1. Cómo funciona (en 2 minutos)
- Una **API** es un mostrador de atención: tu app le manda un pedido por internet ("dame el puntaje de Interestelar") y la otra empresa responde con datos.
- La **clave (API key)** es tu documento: les dice quién pide, para controlar el uso gratuito.
- **La clave es secreta.** Nunca va en el código ni en GitHub: va en las *variables de entorno* de Vercel. Tu app las lee desde ahí.
- Flujo: **navegador → tu API en Vercel → (TMDB, OMDb, Gemini, Supabase)**. El navegador nunca ve las claves.

## 2. Qué necesitás (4 servicios, 5 valores)
| # | Servicio | Para qué | Variable en Vercel | Costo |
|---|---|---|---|---|
| 1 | Supabase | cuentas, Mi Lista, reseñas | `SUPABASE_URL` y `SUPABASE_PUBLISHABLE_KEY` | gratis |
| 2 | TMDB | puntaje de películas y series | `TMDB_API_KEY` | gratis (no comercial) |
| 3 | OMDb | puntaje de IMDb | `OMDB_API_KEY` | gratis, 1000 pedidos/día |
| 4 | Google AI Studio (Gemini) | asistente de IA | `GEMINI_API_KEY` (+ `GEMINI_MODEL`) | gratis con límites |
Libros y cómics no necesitan clave por ahora. Además: cuenta de GitHub y de Vercel (gratis).

## 3. Orden recomendado (todo en una tarde)
**Paso 0 – Subir y desplegar (sin ninguna clave).** Probá que la app abra en modo demo.
1. github.com → *New repository* (privado) → subir el contenido de la carpeta `buen_rato` (no el .zip).
2. vercel.com → entrar con GitHub → *Add New → Project* → elegir el repositorio → *Deploy*.
3. Abrir `https://TU-APP.vercel.app` y `https://TU-APP.vercel.app/api/estado`.

**Paso 1 – Supabase.**
1. supabase.com → *Start your project* → *New project* (guardá la contraseña de la base).
2. Menú *SQL Editor* → *New query* → pegar todo `supabase/schema.sql` → *Run*. Debe decir "Success".
3. *Settings → API Keys*: copiar la **Project URL** (o desde el botón *Connect*) y la **Publishable key** (`sb_publishable_...`). Si solo ves la clave "anon" antigua, también sirve (ponela en `SUPABASE_ANON_KEY`).
   **Nunca uses la "secret" ni "service_role".**
4. *Authentication → Providers → Email*: desactivar *Confirm email* (solo para la demo).

**Paso 2 – TMDB.**
1. themoviedb.org → *Join TMDB* (cuenta gratis) y confirmar el correo.
2. Entrar a `themoviedb.org/settings/api` → solicitar la clave (*Request an API Key*). El formulario pide tipo de uso (elegí educativo/personal), nombre y descripción del proyecto ("trabajo final de Modelado de Software: app de recomendaciones") y datos de contacto.
3. Copiar la **API Key (v3)** (cadena de 32 caracteres) → `TMDB_API_KEY`.
4. Prueba: pegar en el navegador `https://api.themoviedb.org/3/movie/157336?api_key=TU_CLAVE` → debe mostrar datos de Interestelar.
5. Obligatorio mostrar: *"This product uses the TMDB API but is not endorsed or certified by TMDB."* (ya agregado en el pie de la app).

**Paso 3 – OMDb.**
1. `omdbapi.com/apikey.aspx` → elegir **Free**, escribir tu correo, resolver el captcha → *Request API Key*.
2. Te llega un correo con la clave: abrilo y, si trae un enlace de activación, tocalo → `OMDB_API_KEY`.
3. Prueba: `https://www.omdbapi.com/?apikey=TU_CLAVE&i=tt0816692` → debe devolver "imdbRating".

**Paso 4 – Gemini.**
1. `aistudio.google.com/apikey` → iniciar sesión con Google → *Create API key*.
2. Copiarla → `GEMINI_API_KEY`.
3. En AI Studio elegí un modelo "Flash" vigente y copiá su nombre exacto a `GEMINI_MODEL` (los nombres cambian seguido). Si el modelo o la cuota fallan, la app **no se rompe**: el asistente cae a respuestas simuladas.

**Paso 5 – Cargar las claves en Vercel.**
1. Proyecto en Vercel → *Settings → Environment Variables*.
2. Agregar una por una (nombre y valor), marcando Production, Preview y Development.
3. *Deployments → ⋯ → Redeploy* (las variables solo se leen en un nuevo despliegue).
4. Abrir `/api/estado`: debe mostrar `"base": true`, puntajes actualizados > 0 y `"ia": "gemini"`.

**Paso 6 – Prueba de punta a punta.** Registrarte → buscar una película → agregarla a Mi Lista → reseñarla con 5 estrellas → pedir en el asistente "tengo 2 horas y quiero suspenso".

## 4. Si algo falla
**Primero abrí `https://TU-APP.vercel.app/api/diagnostico`**: te dice si Supabase responde, si el registro por correo está habilitado, si hay que confirmar el correo y si las tablas tienen permisos.
- `"correo_habilitado": false` → Supabase > Authentication > Sign In / Providers > **Email** > activar.
- `"confirmar_correo": true` → en el mismo lugar, desactivar **Confirm email** (para la demo).
- Tablas con `permission denied` → pegar `supabase/arreglo_permisos.sql` en el SQL Editor y ejecutar.

| Síntoma | Causa probable |
|---|---|
| `/api/estado` dice `"base": false` | falta `SUPABASE_URL` o la clave, o no hiciste Redeploy |
| Registro: "Revisá tu correo" | quedó activo *Confirm email* en Supabase |
| "Sesión vencida" | volver a ingresar |
| Puntajes siguen iguales | clave mal copiada (espacios) o falta Redeploy; el catálogo se refresca cada 6 h |
| El asistente responde genérico | `GEMINI_API_KEY` o `GEMINI_MODEL` incorrectos (usa la IA simulada) |
| Error 401/403 de TMDB/OMDb | clave sin activar o mal copiada |

## 5. Para el trabajo escrito
Mencioná: arquitectura de 3 capas (navegador, API serverless, servicios externos), claves en variables de entorno, seguridad por usuario (RLS) y que TMDB/OMDb requieren licencia comercial si la app se monetiza.
