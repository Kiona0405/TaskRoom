PYTHON ?= /opt/homebrew/bin/python3.13
VENV_PYTHON := .venv/bin/python
DIST_DIR := dist/release

.PHONY: build run

build: .venv/.requirements-installed
	rm -rf build/bdist.macosx-*
	$(VENV_PYTHON) setup.py py2app --dist-dir $(DIST_DIR)

run: build
	open "$(DIST_DIR)/Task Room.app"

$(VENV_PYTHON):
	$(PYTHON) -m venv .venv

.venv/.requirements-installed: requirements-mac.txt $(VENV_PYTHON)
	$(VENV_PYTHON) -m pip install -r requirements-mac.txt
	touch $@

# Compatibility alias for normal Codex startup.
.PHONY: codex
codex:
	codex

.PHONY: install-skill
install-skill:
	$(PYTHON) install_skill.py

.PHONY: k8s-add k8s-remove
k8s-add k8s-remove: export CONTEXT ?= $(shell kubectl config current-context)
k8s-add k8s-remove: export NAMESPACE ?= default
k8s-add k8s-remove:
	$(PYTHON) kube_setup.py $(patsubst k8s-%,%,$@)
