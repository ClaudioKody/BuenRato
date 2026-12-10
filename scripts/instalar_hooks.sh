#!/bin/sh
# Activa los controles automaticos de commit (una vez por clon del repositorio).
git config core.hooksPath .githooks && echo "Hooks activados: commit-msg (Conventional Commits) y pre-commit (ruff + pruebas)."
