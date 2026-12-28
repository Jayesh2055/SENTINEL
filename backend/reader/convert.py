import base64
import io
import json
import re
import subprocess
import sys
import warnings
import zipfile
from pathlib import Path

from PIL import Image, ImageOps


def run(*cmd):
    return subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=120 if cmd[0] == 'libreoffice' else 45,
    ).stdout


def ocr(file):
    return (
        run("tesseract", str(file), "stdout", "-l", "eng+hin")
        .decode("utf8", "replace")
        .strip()
    )


def scan_page(pdf, n):
    run("pdftoppm", "-f", n, "-l", n, "-scale-to", "1850",
        "-singlefile", "-png", pdf, "scan")
    return ocr("scan.png")


def convert():
    ext = sys.argv[1]
    raw = sys.stdin.buffer.read(67108865)
    if not 0 < len(raw) <= 67108864:
        raise ValueError()
    if ext in ("jpg", "jpeg", "png", "webp"):
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        Image.MAX_IMAGE_PIXELS = 26000000
        im = Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"])
        if getattr(im, "is_animated", False):
            raise ValueError()
        im = ImageOps.exif_transpose(im)
        im.thumbnail((2000, 2000))
        canvas = Image.new("RGB", im.size, "white")
        rgba = im.convert("RGBA")
        canvas.paste(rgba, mask=rgba.getchannel("A"))
        if min(canvas.size) < 128:
            framed = Image.new(
                "RGB", (max(256, canvas.width), max(256, canvas.height)), "white"
            )
            framed.paste(
                canvas,
                (
                    (framed.width - canvas.width) // 2,
                    (framed.height - canvas.height) // 2,
                ),
            )
            canvas = framed
        canvas.save("image.jpg", "JPEG", quality=89)
        photo = base64.b64encode(Path("image.jpg").read_bytes()).decode()
        return {"photo": photo, "pages": [["Photo · OCR", ocr("image.jpg")]]}
    if ext == "pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError()
    elif ext in ("doc", "ppt"):
        if not raw.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):
            raise ValueError()
    elif ext == "rtf":
        if not raw.startswith(b"{\\rtf"):
            raise ValueError()
    elif ext in ("pptx", "docx", "odt", "odp"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            items = z.infolist()
            if len(items) > 3000 or sum(x.file_size for x in items) > 180000000:
                raise ValueError()
            if any(
                x.flag_bits & 1
                or "vbaproject" in x.filename.lower()
                or x.filename.startswith("/")
                or ".." in x.filename.split("/")
                for x in items
            ):
                raise ValueError()
            need = {"docx": "word/document.xml", "pptx": "ppt/presentation.xml"}.get(
                ext, "content.xml"
            )
            if need not in z.namelist():
                raise ValueError()
    else:
        raise ValueError()
    src = Path("source." + ext)
    src.write_bytes(raw)
    if ext != "pdf":
        run(
            "libreoffice",
            "-env:UserInstallation=file:///tmp/profile",
            "--headless",
            "--norestore",
            "--nodefault",
            "--convert-to",
            "pdf",
            "--outdir",
            "/tmp",
            str(src),
        )
    pdf = "source.pdf"
    count = int(re.search(rb"(?m)^Pages:\s*(\d+)", run("pdfinfo", pdf)).group(1))
    if count > 100:
        return {"error": "This file exceeds 100 rendered pages. Split it first."}
    pages = []
    label = "Slide" if ext in ("ppt", "pptx", "odp") else "Page"
    # Poppler separates pages with form feeds, including empty pages.
    rendered = run("pdftotext", "-layout", pdf, "-").decode("utf8", "replace").split("\f")
    if len(rendered) != count + 1:
        raise ValueError()
    deep = sys.argv[2:3] == ["visual"]
    previews = []
    # Ignore tiny decorative icons. Page order comes from the rendered PDF.
    images = set()
    try:
        for line in run("pdfimages", "-list", pdf).splitlines():
            fields = line.split()
            if len(fields) >= 5 and fields[2] == b"image":
                if int(fields[3]) * int(fields[4]) >= 40000:
                    images.add(int(fields[0]))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    for i in range(1, count + 1):
        n = str(i)
        text = rendered[i - 1].strip()
        loc = label + " " + n
        if deep:
            try:
                run("pdftoppm", "-f", n, "-l", n, "-scale-to", "1280",
                    "-singlefile", "-jpeg", "-jpegopt", "quality=78", pdf, "view")
                picture = Path("view.jpg").read_bytes()
                if len(picture) > 240000:
                    with Image.open(io.BytesIO(picture)) as im:
                        im.thumbnail((960, 960))
                        im.save("view.jpg", quality=60)
                    picture = Path("view.jpg").read_bytes()
                previews.append(base64.b64encode(picture).decode() if len(picture) <= 240000 else "")
            except (OSError, subprocess.SubprocessError):
                previews.append("")
        if len(text) < 65 or i in images:
            try:
                scan = scan_page(pdf, n)
            except (subprocess.SubprocessError, OSError):
                scan = ""
            original = " ".join(text.casefold().split())
            extra = [line.strip() for line in scan.splitlines()
                     if line.strip() and " ".join(line.casefold().split()) not in original]
            if extra:
                text = "\n".join([text, *dict.fromkeys(extra)]).strip()
                loc += " · OCR"
        if len(text) > 60000:
            raise ValueError()
        pages.append([loc, text])
    return {"pages": pages, "previews": previews}


try:
    print(json.dumps(convert(), ensure_ascii=False))
except Exception:  # noqa: BLE001 - isolate parser errors and never expose input or traces
    print(
        json.dumps(
            {
                "error": "Cannot read this file. Check its format, password and page complexity."
            }
        )
    )
