# Common tasks. Backend: Python venv in backend/.venv. Frontend: pnpm in frontend/.
PY := backend/.venv/bin

.PHONY: install install-backend install-frontend build run dev-frontend test test-backend test-frontend lint typecheck

install: install-backend install-frontend

install-backend:
	python3 -m venv backend/.venv
	$(PY)/pip install -e "backend[dev,notebook]"

install-frontend:
	cd frontend && pnpm install

build:
	cd frontend && pnpm build

# Serves the API and the built UI on http://localhost:8500 (sign-in returns here).
run:
	cd backend && .venv/bin/uvicorn ai_platform_simulation.main:app --port 8500

# Vite dev server; proxies /api and /auth to `make run`.
dev-frontend:
	cd frontend && pnpm dev

test: test-backend test-frontend

test-backend:
	cd backend && .venv/bin/pytest --cov=ai_platform_simulation --cov-report=term-missing

test-frontend:
	cd frontend && pnpm test

lint:
	cd backend && .venv/bin/ruff check src tests

typecheck:
	cd frontend && pnpm typecheck
