# Cómo trabajamos en este repositorio

## Ramas (Git Flow simplificado)
| Rama | Para qué | Se crea desde | Se integra en |
|---|---|---|---|
| `main` | Producción. Vercel la despliega sola | – | – |
| `develop` | Integración de lo que viene | `main` | `main` (release) |
| `feature/<tema>` | Funcionalidad nueva | `develop` | `develop` |
| `fix/<tema>` | Corrección de un error | `develop` (o `main` si es urgente: *hotfix*) | `develop` |
| `docs/<tema>` | Solo documentación | `develop` | `develop` |

Ciclo: `git checkout develop` → `git checkout -b feature/mi-tema` → commits pequeños → pull request a `develop` → CI en verde → merge `--no-ff` → cuando hay una versión estable, `develop` → `main` y se etiqueta (`v1.1.0`).

## Commits (Conventional Commits)
Formato: `tipo(alcance): descripción en minúsculas, sin punto, hasta 72 caracteres`

| Tipo | Uso |
|---|---|
| `feat` | funcionalidad nueva |
| `fix` | corrección de un error |
| `docs` | documentación |
| `refactor` | cambia el código sin cambiar el comportamiento |
| `test` | pruebas |
| `chore` / `ci` / `build` | mantenimiento, automatización, empaquetado |
| `style` / `perf` | formato / rendimiento |

Reglas: **un commit = un cambio pequeño y entendible**; el cuerpo (opcional, tras una línea en blanco) explica *por qué*, no *qué*.
Ejemplos: `feat(catalogo): agregar filtro por plataforma` · `fix(servicio): recuperar ficha fuera del catálogo` · `docs(readme): explicar la arquitectura`.

## Controles automáticos
`make hooks` activa dos hooks que **frenan el commit** si algo no cumple:
1. `commit-msg`: valida el formato del mensaje (`scripts/revisar_commit.py`).
2. `pre-commit`: corre `ruff check .` y todas las pruebas.

El CI (GitHub Actions) repite los controles en cada push y pull request y además revisa los mensajes de commit del PR.

## Estilo de código
- Reglas en `pyproject.toml` (`[tool.ruff]`): errores, imports y variables sin uso, *bugbear* y modernización.
- Código corto y legible: si un fragmento generado por IA se puede resumir sin perder funcionalidad, se resume y las pruebas deben seguir en verde.
