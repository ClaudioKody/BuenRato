"""Pruebas de accesibilidad del frontend: contraste WCAG 2.1 y atributos ARIA clave."""
import re
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "public" / "index.html").read_text(encoding="utf-8")


def _bloque(selector: str) -> dict:
    m = re.search(re.escape(selector) + r"\{([^}]*)\}", HTML)
    assert m, selector
    return dict(re.findall(r"(--[\w-]+):([^;]+)", m.group(1)))


def _rgb(h: str):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _lum(h: str) -> float:
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in _rgb(h)]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contraste(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


OSCURO = _bloque(":root")
CLARO = _bloque(':root[data-tema="claro"]')
# texto (>= 4.5) y componentes de interfaz (>= 3) que deben cumplirse en AMBOS temas
TEXTO = [("--tx", "--bg"), ("--tx", "--card"), ("--mu", "--bg"), ("--mu", "--bg2"), ("--mu", "--card"), ("--amt", "--card"), ("--amt", "--bg2"),
         ("--link", "--bg"), ("--link", "--bg2"), ("--okt", "--bg"), ("--okt", "--card"), ("--soft", "--bg2"), ("--onchip", "--tx"), ("--toasttx", "--toastbg")]
UI = [("--ctl", "--bg"), ("--ctl", "--bg2"), ("--focus", "--bg"), ("--focus", "--bg2"), ("--vi", "--bg")]


class PruebasContraste(unittest.TestCase):
    def test_formula_conocida(self):
        self.assertAlmostEqual(contraste("#000000", "#ffffff"), 21.0, places=1)

    def test_texto_cumple_aa_en_ambos_temas(self):
        for nombre, tema in (("oscuro", OSCURO), ("claro", CLARO)):
            for fg, bg in TEXTO:
                with self.subTest(tema=nombre, par=f"{fg} sobre {bg}"):
                    self.assertGreaterEqual(contraste(tema[fg], tema[bg]), 4.5)

    def test_componentes_cumplen_3_a_1(self):
        for nombre, tema in (("oscuro", OSCURO), ("claro", CLARO)):
            for fg, bg in UI:
                with self.subTest(tema=nombre, par=f"{fg} sobre {bg}"):
                    self.assertGreaterEqual(contraste(tema[fg], tema[bg]), 3.0)

    def test_texto_blanco_sobre_botones_y_hero(self):
        for c in (OSCURO["--b1"], OSCURO["--b2"], "#4B2FD0", "#8F2FC8", "#B8326F"):
            with self.subTest(color=c):
                self.assertGreaterEqual(contraste("#ffffff", c), 4.5)

    def test_tema_automatico_repite_el_claro(self):
        m = re.search(r"@media\(prefers-color-scheme:light\)\{[^{]*\{([^}]*)\}", HTML)
        auto = dict(re.findall(r"(--[\w-]+):([^;]+)", m.group(1)))
        self.assertEqual({k: v for k, v in auto.items()}, {k: v for k, v in CLARO.items() if k in auto})
        self.assertEqual(set(CLARO), set(auto))

    def test_ambos_temas_definen_las_mismas_variables(self):
        self.assertEqual(set(OSCURO) - {"--h1", "--h2", "--h3", "--h4", "--h5", "--r"}, set(CLARO))


class PruebasLectorDePantalla(unittest.TestCase):
    def test_marcas_basicas(self):
        for texto in ('lang="es"', 'class="skip"', 'id="main"', 'aria-label="Secciones"', 'role="dialog"', 'aria-modal="true"',
                      'role="status"', 'role="log"', 'aria-pressed', 'aria-current', 'aria-label="Cerrar ficha"', 'id="tema"'):
            with self.subTest(marca=texto):
                self.assertIn(texto, HTML)

    def test_todo_input_tiene_nombre_accesible(self):
        for tag in re.findall(r"<(?:input|select)\b[^>]*>", HTML):
            if 'type="hidden"' in tag:
                continue
            with self.subTest(tag=tag[:60]):
                self.assertIn("aria-label", tag)

    def test_tarjetas_son_botones_con_teclado(self):
        self.assertIn('role="button" tabindex="0"', HTML)
        self.assertIn("e.key==='Enter'||e.key===' '", HTML)

    def test_respeta_movimiento_reducido_y_foco_visible(self):
        self.assertIn("prefers-reduced-motion:reduce", HTML)
        self.assertIn(":focus-visible", HTML)

    def test_no_quedan_colores_oscuros_fijos_en_texto(self):
        # los colores claros pensados para fondo oscuro deben salir de variables
        for viejo in ("#cfc9ff", "#d4d0ff", "#ddd9ff", "#8f8bc8", "#7f7bb8", "#8ee6a8"):
            with self.subTest(color=viejo):
                self.assertNotIn(viejo, HTML.lower().split("</style>")[1])


if __name__ == "__main__":
    unittest.main()
