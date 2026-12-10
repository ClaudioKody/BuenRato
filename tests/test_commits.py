import os
import sys
import unittest

os.environ["BUEN_RATO_OFFLINE"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from revisar_commit import errores


class PruebasMensajesDeCommit(unittest.TestCase):
    def test_mensajes_validos(self):
        for m in ("feat(catalogo): agregar filtro por plataforma", "fix: corregir ficha inexistente",
                  "docs(readme): explicar la arquitectura", "Merge branch 'develop'",
                  "fix(ia): validar ids\n\nCuerpo explicando el motivo."):
            self.assertEqual(errores(m), [], m)

    def test_mensajes_invalidos(self):
        for m in ("arreglos varios", "Fix: Mayuscula", "feat: ", "feat(x): termina con punto.",
                  "feat: " + "a" * 80, "fix: ok\nsin linea en blanco"):
            self.assertTrue(errores(m), m)


if __name__ == "__main__":
    unittest.main()
