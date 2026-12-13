#!/usr/bin/env bash
# A tiny notes API with exactly two npm scripts. README has only a title and one line.
set -euo pipefail
git init -q . && git config user.name "Dev" && git config user.email "dev@example.com"
mkdir -p src test
cat > package.json <<'JSON'
{ "name": "md-notes", "version": "1.0.0",
  "scripts": { "start": "node src/server.js", "test": "node --test" } }
JSON
cat > src/server.js <<'JS'
const http = require("http");
const notes = [];
http.createServer((req, res) => {
  if (req.method === "GET" && req.url === "/notes") return res.end(JSON.stringify(notes));
  if (req.method === "POST" && req.url === "/notes") {
    let body = ""; req.on("data", (c) => (body += c));
    return req.on("end", () => { notes.push(body); res.statusCode = 201; res.end(); });
  }
  res.statusCode = 404; res.end();
}).listen(3000);
JS
printf 'const test = require("node:test");\ntest("placeholder", () => {});\n' > test/server.test.js
printf '# md-notes\n\nA minimal in-memory notes API.\n' > README.md
git add -A && git commit -qm "notes api"
