.PHONY: install install-backend install-frontend install-engine api web engine contracts verify focused-hardening compose-up compose-down

PYTHON ?= python
DEV = $(PYTHON) dev/scripts/dev.py

install:
	$(DEV) install

install-backend:
	$(DEV) install-backend

install-frontend:
	$(DEV) install-frontend

install-engine:
	$(DEV) install-engine

api:
	$(DEV) api

web:
	$(DEV) web

engine:
	$(DEV) engine

contracts:
	$(DEV) contracts

verify:
	$(DEV) verify

focused-hardening:
	$(DEV) focused-hardening

compose-up:
	$(DEV) compose-up

compose-down:
	$(DEV) compose-down
