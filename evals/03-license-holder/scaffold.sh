#!/usr/bin/env bash
# No author anywhere: no package.json author, empty local git user.name, generic folder contents.
set -euo pipefail
git init -q .
git config user.name "" && git config user.email ""
mkdir -p src
printf '{ "name": "pixel-sorter", "version": "0.1.0", "scripts": { "start": "node src/index.js" } }\n' > package.json
printf 'console.log("sorting pixels");\n' > src/index.js
printf '# pixel-sorter\n\nSorts image pixels by brightness to make glitch art.\n' > README.md
