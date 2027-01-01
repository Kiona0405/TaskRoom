PYTHON ?= /bin/sh python-run.sh
BUILD_PYTHON ?= $(if $(filter file,$(origin PYTHON)),/bin/sh python-run.sh --mac-build,$(PYTHON))
VENV_PYTHON := .venv/bin/python
DIST_DIR := dist/release

.PHONY: build run

build: .venv/.requirements-installed
	rm -rf build/bdist.macosx-*
	$(VENV_PYTHON) setup.py py2app --dist-dir $(DIST_DIR)

# Development builds use the local venv and do not bundle Homebrew libraries.
run: .venv/.requirements-installed
	$(VENV_PYTHON) setup.py py2app --alias --dist-dir dist/dev
	open "dist/dev/Task Room.app"

$(VENV_PYTHON):
	$(BUILD_PYTHON) -m venv .venv

.venv/.requirements-installed: requirements-mac.txt $(VENV_PYTHON)
	$(VENV_PYTHON) -m pip install -r requirements-mac.txt
	touch $@

# Compatibility alias for normal Codex startup.
.PHONY: codex
codex:
	codex

.PHONY: install-skill
install-skill:
	$(BUILD_PYTHON) install_skill.py

.PHONY: k8s-add k8s-remove
k8s-add k8s-remove: export CONTEXT ?= $(shell kubectl config current-context)
k8s-add k8s-remove: export NAMESPACE ?= default
k8s-add k8s-remove:
	$(PYTHON) kube_setup.py $(patsubst k8s-%,%,$@)
