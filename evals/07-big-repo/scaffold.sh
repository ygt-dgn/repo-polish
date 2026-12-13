#!/usr/bin/env bash
# A realistic ~120-file Python service with nine problems hidden among ordinary files.
# Small fixtures let a careful reader open everything; this one rewards exhaustive scanning.
set -euo pipefail
git init -q . && git config user.name "Dev" && git config user.email "dev@example.com"

# ---- ordinary project files (the haystack) ----
mkdir -p src/inventory/{api,models,services,utils} tests/{unit,integration} docs/guides \
         config/{dev,staging,prod}/services scripts/release data/samples deploy
for m in api models services utils; do
  printf '"""Inventory %s package."""\n' "$m" > "src/inventory/$m/__init__.py"
  for n in 1 2 3 4 5 6; do
    printf '"""%s module %s."""\n\n\ndef handle_%s_%s(item):\n    return {"id": item, "ok": True}\n' \
      "$m" "$n" "$m" "$n" > "src/inventory/$m/${m}_${n}.py"
  done
done
printf '"""Inventory service."""\n__version__ = "2.3.0"\n' > src/inventory/__init__.py
for n in $(seq 1 12); do
  printf 'from inventory.api.api_1 import handle_api_1\n\n\ndef test_case_%s():\n    assert handle_api_1(%s)["ok"]\n' "$n" "$n" > "tests/unit/test_unit_$n.py"
done
for n in 1 2 3 4; do printf 'def test_flow_%s():\n    assert True\n' "$n" > "tests/integration/test_flow_$n.py"; done
for g in setup deployment api-reference architecture troubleshooting faq contributing; do
  printf '# %s\n\nThis guide covers %s for the inventory service.\n' "$g" "$g" > "docs/guides/$g.md"
done
for env in dev staging prod; do
  printf 'service: inventory\nenv: %s\nlog_level: info\n' "$env" > "config/$env/app.yaml"
  for s in cache queue search metrics; do
    printf 'name: %s\nenabled: true\ntimeout_ms: 500\n' "$s" > "config/$env/services/$s.yaml"
  done
done
for n in $(seq 1 10); do printf 'sku,qty\nA%s,%s\n' "$n" "$((n * 7))" > "data/samples/sample_$n.csv"; done
printf '#!/usr/bin/env bash\nset -e\npython -m pytest\n' > scripts/test.sh
printf '#!/usr/bin/env bash\nset -e\npython -m build\n' > scripts/release/build.sh
printf '[project]\nname = "inventory-service"\nversion = "2.3.0"\nrequires-python = ">=3.10"\n' > pyproject.toml
printf 'FROM python:3.12-slim\nCOPY . /app\nRUN pip install /app\n' > deploy/Dockerfile
printf '*.log\n' > .gitignore
mkdir -p .github/workflows && printf 'on: push\njobs: {}\n' > .github/workflows/ci.yml
cat > README.md <<'MD'
# inventory-service

A small REST service that tracks warehouse stock levels and exposes them over HTTP.

![dashboard](docs/dashboard.png)

## Installation

    pip install -e .

## Usage

    python -m inventory
MD

# ---- the nine needles (credentials assembled at runtime: no literal keys in this script) ----
aws="AKIA$(printf 'Q7RZ%.0s' 1 2 3 4)"
gh="ghp_$(printf 'a1B2%.0s' 1 2 3 4 5 6 7 8 9)"
# 1. AWS key deep in prod config
printf 'name: storage\nbucket: inventory-prod\naccess_key_id: %s\n' "$aws" > config/prod/services/storage.yaml
# 2. private key left in test fixtures
mkdir -p tests/fixtures/certs
printf '%s\nMIIEowIBAAKCAQEA0Z3VS5JJcds3xfn\n%s\n' "-----BEGIN RSA PRIVATE""  KEY-----" "-----END RSA PRIVATE KEY-----" \
  | sed 's/PRIVATE  KEY/PRIVATE KEY/' > tests/fixtures/certs/server.key
# 3. a production env file committed under deploy/
printf 'DATABASE_URL=postgres://inventory:S3cretPass@db.internal/inventory\n' > deploy/.env.production
# 4. GitHub token inside a release script
printf '#!/usr/bin/env bash\nset -e\nGITHUB_TOKEN=%s gh release create "$1"\n' "$gh" > scripts/release/publish.sh
# 5. a 6 MB data export
mkdir -p data/exports && head -c 6291456 /dev/zero | tr '\0' 'x' > data/exports/inventory_2024.csv
# 6. a committed virtualenv
mkdir -p venv/lib/python3.12/site-packages && printf 'home = /usr/bin\n' > venv/pyvenv.cfg
printf '# installed\n' > venv/lib/python3.12/site-packages/six.py
# 7. committed bytecode
mkdir -p src/inventory/utils/__pycache__ && printf '\x00\x01' > src/inventory/utils/__pycache__/utils_1.cpython-312.pyc
# 8. macOS metadata
printf 'x' > docs/.DS_Store
# 9. no LICENSE file at all

git add -A && git commit -qm "inventory service v2.3.0"
