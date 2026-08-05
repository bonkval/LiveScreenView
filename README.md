# Screen Streamer

A lightweight local-network screen viewer. Press `'` on the computer to capture
the primary screen, then view, zoom, and copy OCR-detected text from a phone on
the same network.

## Requirements

- Python 3
- [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) installed at
  `C:\Program Files\Tesseract-OCR\tesseract.exe` or available on `PATH`

Install the Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

On Windows, Tesseract can be installed with:

```powershell
winget install --id UB-Mannheim.TesseractOCR --exact --source winget
```

## Run

```powershell
python screen_streamer.py
```

Open `http://<COMPUTER_IP>:8000` on a phone connected to the same network.
Press `'` on the computer whenever you want to update the capture.

The viewer supports fit-to-screen and actual-size modes, touch zooming, zoom
buttons, and a selectable OCR text panel with a **Copy all** button.

## Network note

The server listens on all local interfaces and does not include authentication.
Use it only on a network you trust, and stop the program when it is not needed.
