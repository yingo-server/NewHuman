# NewHuman v2 developer entry points. Run from anywhere.
V2_DIR := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
API := cd "$(V2_DIR)apps/api" &&
WEB := cd "$(V2_DIR)apps/web" &&

.PHONY: install test lint check web build images api up down logs

install:
	$(API) python3 -m pip install -e '.[dev]'
	$(WEB) npm install

test:
	$(API) python3 -m pytest -q
	$(WEB) npm test

lint:
	$(API) ruff check . && ruff format --check . && mypy src
	$(WEB) npm run lint

check: lint test
	$(WEB) npm run build

web:
	$(WEB) npm run dev -- --host 0.0.0.0 --port 5173

api:
	$(API) uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000

build:
	$(WEB) npm run build

images:
	docker compose --env-file "$(V2_DIR).env" -f "$(V2_DIR)infra/docker-compose.yml" build

up:
	docker compose --env-file "$(V2_DIR).env" -f "$(V2_DIR)infra/docker-compose.yml" up -d --build

down:
	docker compose --env-file "$(V2_DIR).env" -f "$(V2_DIR)infra/docker-compose.yml" down

logs:
	docker compose --env-file "$(V2_DIR).env" -f "$(V2_DIR)infra/docker-compose.yml" logs -f
