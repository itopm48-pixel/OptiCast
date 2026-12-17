PYTHON ?= python

.PHONY: docs-gen docs-dev docs-build

docs-gen:
	$(PYTHON) scripts/gen_docs.py

docs-dev: docs-gen
	npm --prefix docs run dev

docs-build: docs-gen
	npm --prefix docs run build
