"""Servidor local de pruebas: python3 local.py  ->  http://localhost:8000"""
from wsgiref.simple_server import make_server
from index import app

if __name__ == "__main__":
    print("http://localhost:8000"); make_server("", 8000, app).serve_forever()
