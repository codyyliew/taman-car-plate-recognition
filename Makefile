.DEFAULT_GOAL := up

.PHONY: up down logs ps env recognition hooks

env:
	@test -f .env || { \
		awk '/change-me/ { generate = "openssl rand -hex 16"; generate | getline secret; close(generate); gsub(/change-me/, secret) } { print }' .env.example > .env; \
		echo "created .env from .env.example with generated passwords"; }

up: env
	docker compose up -d --build
	@printf "waiting for api"; \
	for attempt in $$(seq 1 60); do \
		curl -fs http://localhost:8000/healthz >/dev/null && break; \
		printf "."; sleep 1; \
	done; \
	curl -fs http://localhost:8000/healthz >/dev/null || { echo " api not healthy, see: make logs" >&2; exit 1; }; \
	echo " ok"
	@echo "admin web  http://localhost:3000"
	@echo "api        http://localhost:8000/docs"
	@echo "plate recognition: make recognition"

down:
	docker compose down

logs:
	docker compose logs -f --tail=20

ps:
	docker compose ps

recognition: env
	cd backend/plate-recognition && set -a && . ../../.env && set +a && uv run python -m backend.main

hooks:
	git config core.hooksPath .githooks
