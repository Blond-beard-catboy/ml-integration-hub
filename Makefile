.PHONY: install test lint format run db-up db-down migrate compose-up compose-down smoke logs

install:
	python -m pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

run:
	uvicorn ml_integration_hub.main:app --reload --app-dir src

db-up:
	docker compose up -d db

db-down:
	docker compose down

migrate:
	alembic upgrade head

compose-up:
	docker compose up --build -d

compose-down:
	docker compose down

smoke:
	./scripts/smoke-test.sh

logs:
	docker compose logs -f api worker publisher rabbitmq
