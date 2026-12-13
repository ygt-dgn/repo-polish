#!/usr/bin/env bash
# Real problems: tracked node_modules and .DS_Store, no LICENSE.
# Decoy: a .env holding a fake AWS key that IS correctly ignored and never committed.
set -euo pipefail
git init -q . && git config user.name "Dev" && git config user.email "dev@example.com"
mkdir -p src node_modules/chalk
printf '{ "name": "habit-tracker", "scripts": { "start": "node src/app.js" } }\n' > package.json
printf 'console.log("habits");\n' > src/app.js
printf 'module.exports = {};\n' > node_modules/chalk/index.js
printf 'x' > .DS_Store
printf '.env\n' > .gitignore
cat > README.md <<'MD'
# habit-tracker

Track daily habits from the command line and see your streaks.

## Installation

    npm install

## Usage

    npm start
MD
git add -A && git commit -qm "first version"
printf 'AWS_ACCESS_KEY_ID=AKIA%s\n' "$(printf 'Q7RZ%.0s' 1 2 3 4)" > .env   # created after the commit, ignored
