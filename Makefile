.PHONY: install install-cv test lint format validate run db-up db-down migrate compose-up compose-down smoke logs

install:
	python -m pip install -e ".[dev]"

install-cv:
	python -m pip install -e ".[dev]"
	python -m pip install --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple torch==2.10.0 torchvision==0.25.0

test:
	pytest -q

validate:
	python scripts/validate_configs.py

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
	docker compose logs -f api worker publisher rabbitmq loki alloy
