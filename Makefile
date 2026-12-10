.PHONY: test lint check run hooks
test:   ## pruebas sin red
	BUEN_RATO_OFFLINE=1 python3 -m pytest -q tests
lint:   ## estilo
	ruff check .
check: lint test   ## todo lo que exige el commit
run:    ## servidor local en modo demo
	BUEN_RATO_OFFLINE=1 python3 local.py
hooks:  ## activa los controles de commit
	sh scripts/instalar_hooks.sh
