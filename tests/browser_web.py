"""Run after npm run build:web. Uses a temporary HTTP server, no MySQL or Ollama."""

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".mjs": "text/javascript",
        ".wasm": "application/wasm",
    }

    def log_message(self, *args):
        pass


def deck():
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr(
            "ppt/presentation.xml", '<root xmlns:r="rels"><sldId r:id="a"/><sldId r:id="b"/></root>'
        )
        z.writestr(
            "ppt/_rels/presentation.xml.rels",
            '<root><Relationship Id="a" Target="slides/slide2.xml"/><Relationship Id="b" Target="slides/slide1.xml"/></root>',
        )
        z.writestr("ppt/slides/slide1.xml", "<root><t>Second slide</t></root>")
        z.writestr("ppt/slides/slide2.xml", "<root><t>First slide</t></root>")
    return buf.getvalue()


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(ROOT / "dist")))
    Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:" + str(server.server_port) + "/"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
            p = browser.new_page(viewport={"width": 1440, "height": 900})
            pdf = browser.new_page()
            pdf.set_content("<p>The summer budget was 900 euros.</p>")
            content = pdf.pdf()
            pdf.close()
            errors = []
            external = []
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.on(
                "request",
                lambda req: (
                    external.append(req.url)
                    if not req.url.startswith((base, "blob:", "data:"))
                    else None
                ),
            )
            p.set_default_timeout(12000)
            p.goto(base)
            expect(p.locator("input[type=password]")).to_have_count(0)
            p.get_by_role("button", name="Open workspace").click()
            p.locator("#example").click()
            expect(p.locator("#input")).to_have_value(
                "What budget did the committee approve for the contract renewal?"
            )
            p.locator("#send").click()
            expect(p.locator(".assistant .answer")).to_contain_text("350 euros")
            p.reload()
            expect(p.locator(".assistant .answer")).to_contain_text("350 euros")
            p.locator("#new").click()
            for name, sample, answer in [
                ("report.pdf", content, "900 euros"),
                ("slides.pptx", deck(), "First slide"),
            ]:
                p.locator("#picker").set_input_files(
                    {"name": name, "mimeType": "application/octet-stream", "buffer": sample}
                )
                expect(p.locator(".file.on")).to_have_count(1, timeout=30000)
                p.locator("#input").fill("Summary of this file")
                p.locator("#send").click()
                expect(p.locator(".assistant .answer")).to_contain_text(answer)
                if name.endswith("pptx"):
                    text = p.locator(".assistant .answer").inner_text()
                    assert text.index("First slide") < text.index("Second slide")
                p.locator("#new").click()
            p.set_viewport_size({"width": 390, "height": 844})
            assert p.evaluate("document.documentElement.scrollWidth") == 390
            p.once("dialog", lambda dialog: dialog.dismiss())
            p.locator("#input").fill("Say hello")
            p.locator("#send").click()
            expect(p.locator("#status")).to_contain_text("Download cancelled")
            assert not errors, errors
            assert not external, external
            print(
                "Browser web tests passed. Sample search, persistence, PDF, slide order, mobile and download consent."
            )
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
