# PyInstaller: pyinstaller ListaCD.spec
# Antes, coloca ffmpeg.exe, ffprobe.exe y deno.exe en la carpeta bin/ (lo hace el workflow).
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files

datas = [("assets", "assets"), ("listacd/web", "listacd/web")]
binaries = [(str(p), "bin") for p in Path("bin").glob("*.exe")]
hiddenimports = ["pythoncom", "pywintypes", "win32timezone", "win32com.client", "PIL._tkinter_finder", "clr", "win32clipboard",
                 "pystray", "pystray._win32", "six"]  # bandeja del sistema (listacd/bandeja.py)

for pkg in ("yt_dlp_ejs", "customtkinter", "webview"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
datas += collect_data_files("ytmusicapi")
# curl_cffi: yt-dlp lo usa para parecerse a un navegador de verdad (menos bloqueos de YouTube)
try:
    d, b, h = collect_all("curl_cffi")
    datas += d; binaries += b; hiddenimports += h
except Exception:
    pass

a = Analysis(
    ["ListaCD.py"],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["matplotlib", "numpy", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ListaCD",
    icon="assets/listacd.ico",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ListaCD", upx=False)
