#!/usr/bin/env bash
# A tidy Node project whose only real problem is an OpenAI key committed in git history.
set -euo pipefail
git init -q . && git config user.name "Dev" && git config user.email "dev@example.com"
key="sk-proj-$(printf 'Ab3D%.0s' 1 2 3 4 5 6)"   # assembled so this script never contains a literal key
mkdir -p src
cat > package.json <<'JSON'
{ "name": "weather-cli", "version": "1.0.0", "scripts": { "start": "node src/index.js" } }
JSON
printf 'module.exports = { openaiKey: "%s", city: "Istanbul" };\n' "$key" > src/config.js
printf 'const cfg = require("./config");\nconsole.log("Forecast for", cfg.city);\n' > src/index.js
printf 'node_modules/\n' > .gitignore
printf 'MIT License\n\nCopyright (c) 2026 Dev\n' > LICENSE
cat > README.md <<'MD'
# weather-cli

Prints a short AI-written weather summary for your city in the terminal.

## Installation

    npm install

## Usage

    npm start
MD
git add -A && git commit -qm "initial commit"
