import os; os.environ["BUEN_RATO_OFFLINE"] = "1"
import unittest
from buen_rato.catalogo import catalogo_demo
from buen_rato.usuario import Usuario, ErrorBuenRato
from buen_rato.recomendador import Recomendador, Asistente_IA, ProveedorIA


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.cat = catalogo_demo()
        self.u = Usuario.registrarse(1, "Ana", "ana@mail.com", "clave123")

    # H1
    def test_registro_y_sesion(self):
        self.u.iniciar_sesion("ana@mail.com", "clave123"); self.assertTrue(self.u.sesion_activa)
        self.u.cerrar_sesion(); self.assertFalse(self.u.sesion_activa)
        with self.assertRaises(ErrorBuenRato): self.u.iniciar_sesion("ana@mail.com", "mala")
        with self.assertRaises(ErrorBuenRato): Usuario.registrarse(2, "X", "sin-arroba", "clave123")

    # H2 + polimorfismo
    def test_polimorfismo_estimar_tiempo(self):
        d = {"pelicula": self.cat.buscar("interestelar")[0]}
        self.assertEqual(d["pelicula"].estimar_tiempo(), 169)
        self.assertEqual(self.cat.buscar("dark")[0].estimar_tiempo(), 26 * 55)
        self.assertEqual(self.cat.buscar("ficciones")[0].estimar_tiempo(), 300)

    def test_puntaje_normalizado_y_top10(self):
        for t in self.cat.titulos: self.assertTrue(0 <= t.puntaje_unificado <= 100)
        top = self.cat.top10("pelicula")
        self.assertEqual(top, sorted(top, key=lambda t: t.puntaje_unificado, reverse=True))

    def test_filtros(self):
        self.assertTrue(all(t.genero == "suspenso" for t in self.cat.buscar(genero="suspenso")))

    # H3
    def test_lista_y_resenas(self):
        t = self.cat.titulos[0]; antes = t.puntaje_unificado
        self.u.mi_lista.agregar_titulo(t)
        with self.assertRaises(ErrorBuenRato): self.u.mi_lista.agregar_titulo(t)
        self.u.mi_lista.cambiar_estado(t, "en curso")
        r = self.u.crear_resena(1, t, 1, "malo")
        self.assertLess(t.puntaje_unificado, antes)       # la reseña suma al puntaje
        self.u.eliminar_resena(r); self.assertEqual(t.puntaje_unificado, antes)
        self.u.mi_lista.quitar_titulo(t); self.assertEqual(self.u.mi_lista.visualizar_lista(), [])
        with self.assertRaises(ErrorBuenRato): self.u.crear_resena(2, t, 9)

    # H4
    def test_recomendacion_por_tiempo(self):
        rec = Recomendador(self.cat)
        r = rec.generar_recomendacion("30 min")
        self.assertTrue(all(t.estimar_tiempo() <= 30 for t in r))
        r = rec.generar_recomendacion("1 a 2 horas")
        self.assertTrue(r and all(t.estimar_tiempo() <= 120 for t in r))

    # H5
    def test_ia_solo_sugiere_del_catalogo(self):
        class IAMentirosa(ProveedorIA):
            def responder(self, m, c, h=None, ctx=None): return {"ids": [999, c[0].id_contenido], "motivo": {}}
        ia = Asistente_IA(Recomendador(self.cat), proveedor=IAMentirosa())
        r = ia.enviar_mensaje(self.u, "tengo 3 horas")
        self.assertEqual(len(r["sugerencias"]), 1)
        self.assertIn("IA", r["aviso"])
        ia.borrar_historial(); self.assertEqual(ia.historial, [])


if __name__ == "__main__":
    unittest.main()
