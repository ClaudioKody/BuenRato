from buen_rato.catalogo import catalogo_demo
from buen_rato.usuario import Usuario
from buen_rato.recomendador import Recomendador, Asistente_IA

cat = catalogo_demo()
u = Usuario.registrarse(1, "Claudio", "demo@example.com", "clave-demo-123")
u.iniciar_sesion("demo@example.com", "clave-demo-123")
u.elegir_preferencias(["suspenso", "ciencia ficcion"], ["pelicula", "libro"])

print("== Top 10 peliculas ==")
for t in cat.top10("pelicula"): print(" ", t.titulo, t.puntaje_unificado)
print("\n== Ficha ==\n", cat.buscar("dark")[0].mostrar_ficha())

u.mi_lista.agregar_titulo(cat.titulos[0]); u.mi_lista.cambiar_estado(cat.titulos[0], "terminado")
u.crear_resena(1, cat.titulos[0], 5, "Increible")
print("\n== Puntaje de Interestelar tras reseña ==", cat.titulos[0].puntaje_unificado)

rec = Recomendador(cat)
print("\n== Tengo 2 horas ==")
for t in rec.generar_recomendacion("1 a 2 horas", usuario=u): print(" ", t.titulo, t.estimar_tiempo(), "min")

ia = Asistente_IA(rec)
r = ia.enviar_mensaje(u, "tengo 3 horas y quiero algo de suspenso")
print("\n==", r["aviso"])
for t, motivo in r["sugerencias"]: print(" ", t.titulo, "-", motivo)
