# SENTINEL

A private, local assistant for general chat, cited file answers and photo analysis. React 19 renders the interface. LangChain retrieves passages from selected files, and LangGraph routes them through quotation and claim checks. The browser and Python FastAPI server run on your computer. Local MySQL stores chat history and retrieval data. Ollama runs the language, vision and embedding models.

## Browser edition on Vercel

The browser edition runs on a visitor’s device. It works while your laptop is off. Use **Try sample notes** to search a document without a model download. Chat uses [SmolLM2 135M](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) via Transformers.js. The first AI request asks permission to download about 160 MB. Speed depends on the device and available memory. This small model is best for short English prompts. Use the local edition for complex questions, long answers and stronger models.

| Feature | Browser edition | Full local app |
| --- | --- | --- |
| Chat history | IndexedDB in the current browser profile | MySQL with separate accounts |
| AI | Small on-device text model | Installed Ollama models |
| Files | Text, Markdown, CSV, JSON, text PDFs and PPTX up to 16 MB each | Up to 64 MB each, including Office formats and photos |
| Document answers | Keyword matches and source outlines. Choose **Explain with sources** for AI on selected excerpts. | Hybrid retrieval, citation checks and whole-deck explanations |
| Images | Embedded text only | Docker reader, OCR and vision models |

Chats and extracted text in the browser edition are visible to anyone using the same browser profile. Deleting browser site data clears them. The model download contacts Hugging Face. The site does not send prompts or document content to an inference service.

### Deploy your own copy

1. Sign in to [Vercel](https://vercel.com/new) with GitHub. Choose the [Hobby plan](https://vercel.com/docs/plans/hobby) for eligible personal projects.
2. Import your copy of this repository. Keep the root directory at `./` and select **Other** if prompted for a framework.
3. Use the settings in [vercel.json](vercel.json). Leave environment variables empty. Never upload your local `.env` or MySQL credentials.
4. Select **Deploy**. Open your assigned URL, select **Open workspace**, then **Try sample notes** and send the suggested question. The result should include 350 euros.

For a local preview of the Vercel build, use Node.js 24 and run these commands at the repository root.

```sh
npm ci --include=dev
npm ci --prefix frontend/browser --ignore-scripts
npm run build:web
python -m http.server 8080 --bind 127.0.0.1 --directory dist
```

Open [the browser preview](http://127.0.0.1:8080). The web build writes only static assets to `dist/`. Use `python -m tests.browser_web` after installing Playwright and Chromium to test the build.

## Quick start for the full local app

Install [Python 3.12](https://www.python.org/downloads/), [Ollama](https://ollama.com/download) and [Docker with Compose](https://docs.docker.com/get-started/get-docker/) using Linux containers. Start Docker and Ollama. Keep Ollama on the same machine. For local-only inference set `OLLAMA_NO_CLOUD=1` in the Ollama service environment. The compiled React interface is included.

1. Clone the repository or extract the ZIP. Open a terminal in the folder containing `sentinel.py`.
2. Check `ollama list`. If you have no local chat model, run `ollama pull gemma3:4b` or install a model that fits your hardware. For hybrid document search, also run `ollama pull nomic-embed-text`. Keyword search works without it.
3. Run the commands for your system from the project folder.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe sentinel.py --quickstart
```

**macOS or Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python sentinel.py --quickstart
```

On first use the quickstart builds the document reader. With no existing database configuration it creates a private `.env`, starts MySQL in Docker on `127.0.0.1:3307` and initializes the seven tables. Downloads can take several minutes. Keep the generated `.env` private and backed up with the database. If you already have a manual MySQL configuration, the script uses it unchanged.

4. Open the full private link printed by the app. Sign in with your existing account or select **Create account** and save the recovery code. Avoid posting terminal screenshots containing the link.

Use Ctrl+C to stop the app. To start again on Windows, run `.\.venv\Scripts\python.exe sentinel.py` with MySQL and Ollama running. On macOS and Linux use `.venv/bin/python sentinel.py`. Add `--quickstart` to start the managed MySQL service again. Add `--text-only` to quickstart to skip building the document reader.

## Existing installations and MySQL

Keep your existing `.env`, MySQL database and browser profile. Back up the database separately before upgrading. Stop the old server before launching the Python server on the same port. The seven tables, passwords, session tokens, saved messages, file references and embeddings use the existing formats. No schema change or history import is needed for an existing MySQL installation. Open [Sentinel](http://127.0.0.1:4317) in your usual browser.

For a **new manual MySQL installation**, run `database/sentinel.sql` and `database/create-user.sql` in Workbench as an administrator. Copy `.env.example` to `.env` and enter the generated password. Start the Python server. The Docker quickstart creates its own database automatically when no configuration is present.

Use your virtual environment's Python executable for the following commands.

| Command | Purpose |
| --- | --- |
| `python sentinel.py --db-check` | Check the MySQL schema and print row counts |
| `python sentinel.py --check` | Test services with temporary synthetic chats, then remove them |
| `python sentinel.py --prepare` | Prepare quickstart services and exit |
| `python sentinel.py --setup` | Rebuild the reader and download the configured Ollama models |
| `python sentinel.py --migrate path/to/history.sqlite` | Import legacy SQLite history into empty MySQL history tables. Set `SENTINEL_IMPORT_EMAIL` to the destination email when accounts already exist. Keep the SQLite file and its WAL together during import. |

## Pick a model for each task

Click **Settings → Models** or the model name at the top. Click **Refresh** after adding a local model. One model is enough to start.

| Task | What the choice controls |
| --- | --- |
| Default chat | General conversations and writing |
| Coding | Recognized programming and debugging requests |
| Documents | File search, evidence checks, study notes and full explanations |
| Vision | Photo questions and diagram scans during upload |

**Auto** uses the configured model when installed, otherwise an available local model. Vision only offers models with image support. Embedding models stay separate. If a saved model is removed, select another or use **Reset models**. Settings are saved per account in the current browser. The theme is shared across accounts in that browser.


**Type a request directly.** Paste a paragraph, error message or code snippet and say what you want done. For example, try “Rewrite this for a customer” followed by your draft on a new line. With files selected, **Auto** interprets each message individually. Try “Make flashcards from slides 4–7”, then “Write a Python function to convert Celsius to Fahrenheit”. You can override Auto for one message in the file menu.

**Try it** — Click **Try sample notes** to load [the sample file](frontend/examples/committee-notes.txt) in a new chat. Send the suggested question. Choose **Explain with sources** to try a checked summary. Check the cited excerpt for 350 euros. Then ask “Which supplier was selected?” The file says no supplier has been selected. An unsupported name would be an error.

## Folder guide

| Path | Contents |
| --- | --- |
| `frontend/browser/`, `vercel.json` | Browser-only storage, document search, model worker and web build settings |
| `frontend/src/` | React components, browser API client and typing suggestions |
| `frontend/index.html`, `frontend/style.css`, `frontend/ui.js` | Page, stylesheet and compiled browser bundle |
| `frontend/examples/` | Sample document for **Try sample notes** |
| `backend/` | Python command line, FastAPI server, authentication, chat, Ollama, file processing and retrieval |
| `backend/reader/` | Dockerfile, conversion worker and Python client for documents and images |
| `database/storage.py`, `database/migrate.py` | MySQL access and optional SQLite import |
| `database/sentinel.sql`, `database/create-user.sql` | MySQL Workbench schema and app account setup |
| `database/container-grants.sql`, `database/test.sql` | Docker permissions and optional test database setup |
| `tests/` | Browser, API, database, reader and offline tests |
| `sentinel.py`, `sentinel.cjs` | Root launchers for Python and npm |
| `requirements.txt`, `package.json`, `package-lock.json` | Project dependencies and build commands |
| `compose.yaml`, `.env.example` | Local MySQL service and configuration template |

Run the commands in this guide from the project root. Keep the private `.env` beside `sentinel.py`. MySQL manages the stored chats and account data. The files under `database/` provide code and setup scripts.

## Frontend development
 
The sign-in page in `frontend/src/Login.jsx` shares the chat interface’s dark and light themes. Use the arrow buttons to cycle through the three spirograph effects. You can pause motion at any time. The shared logo in `frontend/src/Mark.jsx` uses Bloom & Orbit at launch, Torus Vortex on hover and Harmonic Ripple while a response is pending. The system reduced-motion setting shows still rings.
 
The React canvas in `frontend/src/Particles.jsx` adapts to light and dark themes. Move the pointer to shift the field or click the background for a burst. Reduced motion keeps the particles still.

For frontend development, install [Node.js 24 or newer](https://nodejs.org/en/download) and run `npm ci`. With the Python environment installed, `npm start` and `npm run quickstart` launch the Python server. On Windows use `npm.cmd` if PowerShell blocks `npm`.

Edit `frontend/src/main.jsx`, `Chat.jsx` or `Workspace.jsx`. Run `npm run dev` in a second terminal alongside `npm start` to watch JSX changes. Refresh the browser to see edits. Stop the watcher and run `npm run build` for the minified production bundle. Run `npm run test:core` without external services. Full tests require an empty, separate `sentineltest` database. See `database/test.sql` for manual MySQL setup. Run `python sentinel.py --test` for the offline Python checks, `python -m unittest tests.test_database tests.test_integration` for database and API tests, and `python -m tests.reader` for Docker conversion checks. Browser tests use `python -m pip install playwright`, `python -m playwright install chromium`, then `python -m tests.browser` with a free local port and the empty test database.

## Privacy and limitations

Use this on a trusted local machine. The app binds to 127.0.0.1 on port 4317 and connects to MySQL on 127.0.0.1, port 3307 for quickstart or typically 3306 for manual setup. Keep these services private. Protect `.env`, encrypt the disk and back up the MySQL schema. Exclude credentials and history from shared copies of this project.

Source matching reduces unsupported claims. OCR, model-generated explanations and image interpretation can be wrong. Verify important facts against the originals.

## Third-party notices

~~~~text
Third-party notices for the browser bundle

Dependencies installed through npm carry their own license files.

react 19.3.1

MIT License

Copyright (c) Meta Platforms, Inc. and affiliates.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


react-dom 19.3.1

MIT License

Copyright (c) Meta Platforms, Inc. and affiliates.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


scheduler 0.28.0

MIT License

Copyright (c) Meta Platforms, Inc. and affiliates.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


lucide-react 1.94.0

ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

~~~~
