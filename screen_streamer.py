import io
import json
import os
import shutil
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import mss
from PIL import Image
from pynput import keyboard

try:
    import pytesseract
except ImportError:
    pytesseract = None

if pytesseract is not None and shutil.which("tesseract") is None:
    default_tesseract = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.isfile(default_tesseract):
        pytesseract.pytesseract.tesseract_cmd = default_tesseract


latest_screenshot = b""
latest_text = ""
screenshot_version = 0
ocr_version = 0
ocr_error = None
lock = threading.Lock()


def run_ocr(image_bytes, version):
    """Extract text without delaying the hotkey or image update."""
    global latest_text, ocr_version, ocr_error
    if pytesseract is None:
        with lock:
            ocr_error = "OCR is unavailable: install pytesseract and Tesseract OCR."
            ocr_version = version
        return

    try:
        image = Image.open(io.BytesIO(image_bytes))
        text = pytesseract.image_to_string(image)
        error = None
    except Exception as exc:
        text = ""
        error = f"OCR failed: {exc}"

    with lock:
        # Do not replace newer OCR data if captures happen in quick succession.
        if version >= ocr_version:
            latest_text = text
            ocr_version = version
            ocr_error = error


def capture_screen():
    global latest_screenshot, screenshot_version, ocr_error
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        sct_img = sct.grab(monitor)
        image_bytes = mss.tools.to_png(sct_img.rgb, sct_img.size)

    with lock:
        screenshot_version += 1
        version = screenshot_version
        latest_screenshot = image_bytes
        ocr_error = None

    threading.Thread(
        target=run_ocr, args=(image_bytes, version), daemon=True
    ).start()


HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=10, user-scalable=yes">
  <title>Live Screen View</title>
  <style>
    :root { color-scheme: dark; font-family: system-ui, sans-serif; }
    * { box-sizing: border-box; }
    body { margin: 0; background: #111; color: #fff; overflow: hidden; }
    header { height: 52px; display: flex; gap: 8px; align-items: center; padding: 8px; background: #202020; }
    button { min-height: 36px; padding: 6px 11px; border: 1px solid #666; border-radius: 7px; background: #333; color: white; font-size: 14px; }
    button:active { background: #555; }
    #status { margin-left: auto; color: #bbb; font-size: 12px; white-space: nowrap; }
    #viewer { height: calc(100vh - 52px); overflow: auto; touch-action: pan-x pan-y pinch-zoom; }
    #screen { display: block; transform-origin: top left; user-select: none; -webkit-user-drag: none; }
    #viewer.fit #screen { width: 100%; height: auto; transform: none !important; }
    #viewer.actual #screen { width: auto; max-width: none; height: auto; }
    #textPanel { display: none; position: fixed; inset: 52px 0 0; background: #171717; padding: 12px; overflow: auto; }
    #textPanel.open { display: block; }
    #ocrText { width: 100%; min-height: calc(100vh - 130px); resize: none; padding: 12px; border: 1px solid #555; border-radius: 8px; background: #fff; color: #111; font: 16px/1.45 system-ui, sans-serif; }
    #textActions { display: flex; gap: 8px; margin-bottom: 10px; align-items: center; }
    #copyResult { color: #9ddd9d; }
  </style>
</head>
<body>
  <header>
    <button id="modeButton">Actual size</button>
    <button id="zoomOut" aria-label="Zoom out">−</button>
    <button id="zoomIn" aria-label="Zoom in">+</button>
    <button id="textButton">Text</button>
    <span id="status">Connecting…</span>
  </header>
  <main id="viewer" class="fit"><img id="screen" alt="Latest screen capture"></main>
  <section id="textPanel">
    <div id="textActions">
      <button id="copyButton">Copy all</button>
      <button id="closeText">Back to image</button>
      <span id="copyResult"></span>
    </div>
    <textarea id="ocrText" readonly placeholder="Waiting for detected text…"></textarea>
  </section>
  <script>
    const viewer = document.querySelector('#viewer');
    const image = document.querySelector('#screen');
    const status = document.querySelector('#status');
    const modeButton = document.querySelector('#modeButton');
    const textPanel = document.querySelector('#textPanel');
    const ocrText = document.querySelector('#ocrText');
    let version = -1;
    let textVersion = -1;
    let scale = 1;
    let fit = true;

    function applyScale() {
      image.style.transform = fit ? 'none' : `scale(${scale})`;
      // Transforms do not affect layout, so preserve a scrollable area.
      if (!fit && image.naturalWidth) {
        image.style.marginRight = `${Math.max(0, image.naturalWidth * (scale - 1))}px`;
        image.style.marginBottom = `${Math.max(0, image.naturalHeight * (scale - 1))}px`;
      } else {
        image.style.marginRight = image.style.marginBottom = '0';
      }
    }

    modeButton.onclick = () => {
      fit = !fit;
      viewer.className = fit ? 'fit' : 'actual';
      modeButton.textContent = fit ? 'Actual size' : 'Fit screen';
      applyScale();
    };
    document.querySelector('#zoomIn').onclick = () => { if (fit) modeButton.click(); scale = Math.min(4, scale + .25); applyScale(); };
    document.querySelector('#zoomOut').onclick = () => { if (fit) modeButton.click(); scale = Math.max(.25, scale - .25); applyScale(); };
    document.querySelector('#textButton').onclick = () => textPanel.classList.add('open');
    document.querySelector('#closeText').onclick = () => textPanel.classList.remove('open');
    document.querySelector('#copyButton').onclick = async () => {
      const result = document.querySelector('#copyResult');
      try {
        await navigator.clipboard.writeText(ocrText.value);
        result.textContent = 'Copied';
      } catch (_) {
        ocrText.focus(); ocrText.select();
        result.textContent = 'Text selected—tap Copy';
      }
      setTimeout(() => result.textContent = '', 2000);
    };

    async function poll() {
      try {
        const response = await fetch('/status', {cache: 'no-store'});
        const data = await response.json();
        if (data.version !== version) {
          version = data.version;
          image.src = `/image?v=${version}`;
        }
        if (data.ocr_version === version) {
          if (textVersion !== data.ocr_version) {
            const textResponse = await fetch(`/text?v=${data.ocr_version}`, {cache: 'no-store'});
            const textData = await textResponse.json();
            ocrText.value = textData.text || '';
            textVersion = data.ocr_version;
          }
          status.textContent = data.ocr_error ? 'Image updated · OCR unavailable' : `Capture ${version} · text ready`;
        } else {
          status.textContent = `Capture ${version} · reading text…`;
        }
      } catch (_) {
        status.textContent = 'Disconnected';
      } finally {
        setTimeout(poll, 500);
      }
    }
    image.onload = applyScale;
    poll();
  </script>
</body>
</html>
"""


class ScreenshotServer(BaseHTTPRequestHandler):
    def send_bytes(self, status, content_type, data, cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            self.send_bytes(200, "text/html; charset=utf-8", HTML.encode())
        elif path == "/image":
            with lock:
                data = latest_screenshot
            if data:
                self.send_bytes(200, "image/png", data, "public, max-age=31536000, immutable")
            else:
                self.send_bytes(404, "text/plain", b"No screenshot yet.")
        elif path == "/status":
            with lock:
                payload = {
                    "version": screenshot_version,
                    "ocr_version": ocr_version,
                    "ocr_error": ocr_error,
                }
            self.send_bytes(
                200, "application/json; charset=utf-8", json.dumps(payload).encode()
            )
        elif path == "/text":
            with lock:
                payload = {"version": ocr_version, "text": latest_text}
            self.send_bytes(
                200, "application/json; charset=utf-8", json.dumps(payload).encode()
            )
        else:
            self.send_bytes(404, "text/plain", b"Not found")

    def log_message(self, format, *args):
        return


def run_server():
    server = ThreadingHTTPServer(("0.0.0.0", 8000), ScreenshotServer)
    print("Web server running! Open http://<DEVICE_1_IP>:8000 on your phone.")
    server.serve_forever()


def on_press(key):
    try:
        if key.char == "'":
            capture_screen()
            print("Screen captured.")
    except AttributeError:
        pass


if __name__ == "__main__":
    capture_screen()
    threading.Thread(target=run_server, daemon=True).start()
    with keyboard.Listener(on_press=on_press) as listener:
        listener.join()
