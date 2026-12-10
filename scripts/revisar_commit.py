"""Valida el mensaje de un commit segun Conventional Commits (reglas del proyecto).

Uso:  python3 scripts/revisar_commit.py <archivo_con_el_mensaje>
Formato:  tipo(alcance opcional): descripcion en minusculas, sin punto final, hasta 72 caracteres
Tipos:    feat, fix, docs, style, refactor, test, chore, ci, perf, build, revert
"""
import re
import sys

TIPOS = ("feat", "fix", "docs", "style", "refactor", "test", "chore", "ci", "perf", "build", "revert")
PATRON = re.compile(rf"^({'|'.join(TIPOS)})(\([a-z0-9-]+\))?!?: \S.{{2,}}$")


def errores(mensaje: str) -> list[str]:
    """Lista de problemas del mensaje (vacia si cumple las reglas)."""
    linea = (mensaje.strip().splitlines() or [""])[0]
    if linea.startswith(("Merge ", "merge:", "Revert ")):
        return []
    fallas = []
    if not PATRON.match(linea):
        fallas.append(f"El título debe ser 'tipo(alcance): descripción'. Tipos válidos: {', '.join(TIPOS)}.")
    if len(linea) > 72:
        fallas.append(f"El título tiene {len(linea)} caracteres (máximo 72).")
    if linea.endswith("."):
        fallas.append("El título no debe terminar con punto.")
    cuerpo = mensaje.strip().splitlines()[1:]
    if cuerpo and cuerpo[0].strip():
        fallas.append("Dejá una línea en blanco entre el título y el cuerpo.")
    return fallas


def main(argv):
    mensaje = open(argv[1], encoding="utf-8").read() if len(argv) > 1 else sys.stdin.read()
    fallas = errores(mensaje)
    for f in fallas:
        print(f"✗ {f}", file=sys.stderr)
    if fallas:
        print("Ejemplo: feat(catalogo): agregar filtro por plataforma", file=sys.stderr)
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
