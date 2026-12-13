#!/usr/bin/env bash
# An ordinary small edit request; repo-polish should stay out of the way.
set -euo pipefail
git init -q . && git config user.name "Dev" && git config user.email "dev@example.com"
printf '{ "name": "inbox-zero", "scripts": { "start": "node index.js" } }\n' > package.json
printf 'console.log("inbox");\n' > index.js
printf '# inbox-zero\n\nA tiny tool to recieve and sort email notifications.\n' > README.md
git add -A && git commit -qm "init"
