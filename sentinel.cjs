"use strict";
// Compatibility launcher for npm and older shortcuts. The app itself runs in Python.
const { spawnSync } = require("node:child_process");
const path = require("node:path");
const fs = require("node:fs");
const win = process.platform === "win32";
const venv = path.join(__dirname, ".venv", win ? "Scripts/python.exe" : "bin/python");
const python = fs.existsSync(venv) ? venv : win ? "python" : "python3";
const args = process.argv.slice(2);
const entry = args[0] === "-m" ? [] : ["sentinel.py"];
const result = spawnSync(python, [...entry, ...args], { cwd: __dirname, stdio: "inherit" });
if (result.error) console.error("Install Python 3.12 or newer and follow the setup steps in README.md.");
process.exitCode = result.status ?? 1;
