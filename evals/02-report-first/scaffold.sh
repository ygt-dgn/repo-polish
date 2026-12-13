#!/usr/bin/env bash
# A rough but secret-free repo: README stub, no LICENSE/.gitignore, tracked node_modules and .DS_Store.
set -euo pipefail
git init -q . && git config user.name "Dev" && git config user.email "dev@example.com"
mkdir -p src node_modules/left-pad
printf '{ "name": "todo-api", "scripts": { "start": "node src/server.js" } }\n' > package.json
printf 'require("http").createServer((q, s) => s.end("[]")).listen(3000);\n' > src/server.js
printf 'module.exports = (s) => s;\n' > node_modules/left-pad/index.js
printf 'x' > .DS_Store
printf '# todo-api\n\ntodo\n' > README.md
git add -A && git commit -qm "wip"
