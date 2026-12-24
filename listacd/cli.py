"""Punto de entrada. Sin argumentos abre la ventana; con un enlace funciona en la terminal.

    ListaCD                                   → interfaz gráfica
    ListaCD <enlace> [--modo audio|mp3]       → prepara los discos desde la terminal
    ListaCD --selftest salida.txt             → comprobación interna (compilación)
"""

from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path


def selftest(out: str) -> int:
    lines, ok = [], True

    def check(name, fn):
        nonlocal ok
        try:
            lines.append(f"[OK] {name}: {fn()}")
        except Exception:
            ok = False
            lines.append(f"[FALLO] {name}:\n{traceback.format_exc()}")

    import tempfile

    from . import __version__, burner
    from .config import find_binary, run

    def ffmpeg_test():
        from .downloader import to_cd_wav, to_mp3, measure_loudness, gain_for, wav_duration

        exe = find_binary("ffmpeg")
        assert exe, "ffmpeg no encontrado"
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "src.opus"
            r = run([exe, "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=48000",
                     "-c:a", "libopus", "-b:a", "160k", str(src)])
            assert r.returncode == 0, r.stderr
            g = gain_for(measure_loudness(src))
            w = to_cd_wav(src, Path(d) / "a.wav", g)
            from . import downloader as dl0
            wav_chain = dl0.LAST_FILTER
            m = to_mp3(src, Path(d) / "a.mp3", g)
            from . import downloader as dl

            return (f"{exe} · wav {wav_duration(w):.2f}s · mp3 {m.stat().st_size} B · "
                    f"ganancia {g} dB · WAV: {wav_chain} · MP3: {dl.LAST_FILTER}")

    check("Versión", lambda: __version__)
    check("ffmpeg", ffmpeg_test)
    check("deno", lambda: find_binary("deno") or "no incluido")
    def ytdlp_check():
        from . import actualizar

        assert actualizar.version_cargada(), "no se pudo importar yt_dlp"
        return actualizar.descripcion()

    check("yt-dlp", ytdlp_check)

    def ytdlp_prueba_check():
        """La prueba de arranque de un yt-dlp descargado (actualizar.py) funciona en este programa: otro
        proceso con --probar-ytdlp carga el yt-dlp de una carpeta por delante del incluido."""
        from . import actualizar

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "yt_dlp").mkdir()
            (Path(d) / "yt_dlp" / "__init__.py").write_text("class YoutubeDL:\n    pass\n", encoding="utf-8")
            (Path(d) / "yt_dlp" / "version.py").write_text("__version__ = '1999.1.1'\n", encoding="utf-8")
            assert actualizar.probar_en_otro_proceso(Path(d), "1999.1.1"), "el yt-dlp descargado no se carga"
        return "OK"

    check("yt-dlp actualizable", ytdlp_prueba_check)
    check("yt-dlp-ejs", lambda: __import__("yt_dlp_ejs").__name__)
    check("ytmusicapi", lambda: __import__("ytmusicapi").__name__)
    check("spotipy", lambda: __import__("spotipy").__name__)
    check("customtkinter", lambda: __import__("customtkinter").__version__)
    check("interfaz web", lambda: all((Path(__file__).parent / "web" / f).exists()
                                      for f in ("index.html", "app.css", "app.js")) and "archivos OK")
    if sys.platform == "win32":
        def webview_check():
            import webview
            from webview.platforms import winforms  # noqa: F401  (carga pythonnet y WebView2)

            return f"pywebview {webview.__version__ if hasattr(webview, '__version__') else ''} + WebView2"
        check("pywebview", webview_check)
    def disc_reader_test():
        import struct

        from .disc_reader import read_disc

        with tempfile.TemporaryDirectory() as d:
            body = struct.pack("<HHIII", 1, 1, 0, 0, 200 * 75) + b"\0" * 8
            (Path(d) / "Track01.cda").write_bytes(b"RIFF" + struct.pack("<I", 36) + b"CDDA" + b"fmt "
                                                  + struct.pack("<I", 24) + body)
            disc = read_disc(Path(d), lookup=False)
            assert disc.kind == "audio" and len(disc.tracks) == 1
            return f"{disc.kind}, {len(disc.tracks)} pista"

    check("lector de CD", disc_reader_test)

    def caratula_test():  # compone y guarda un PDF sin red (fuentes y PDF de Pillow dentro del .exe)
        import tempfile

        from . import caratula, inlay
        o = caratula.Opciones("Artista", "Disco", [(f"Canción {n}", 200.0) for n in range(1, 13)])
        o.fronts.append(caratula.Opcion("Generada")); o.backs.append(caratula.Opcion("Generada"))
        with tempfile.TemporaryDirectory() as d:
            pdf = caratula.guardar_pdf(o, 0, 0, Path(d) / "Carátula.pdf")
            assert pdf.read_bytes()[:4] == b"%PDF"
        return f"PDF A4 a {inlay.DPI} ppp, fuente {inlay.load_font(20).getname()[0]}"

    check("carátulas", caratula_test)

    def estilos_test():  # portadas en local, etiqueta del disco y fuentes de Windows que usan
        import tempfile

        from . import caratula, estilos
        o = caratula.Opciones("Yo", "Lista", [(f"Canción {n}", 200.0) for n in range(1, 13)], oficial=False)
        o.fronts += [caratula.Opcion(e.nombre, estilo=e.clave) for e in estilos.ESTILOS]
        for i in range(len(o.fronts)):
            caratula.delantera(o, i)
        with tempfile.TemporaryDirectory() as d:
            assert caratula.guardar_etiqueta_pdf(o, 1, "arco", 41, False, Path(d) / "E.pdf").read_bytes()[:4] == b"%PDF"
        fuentes = ", ".join(f"{k}: {estilos.fuente(k, 20).getname()[0]}" for k in ("mano", "senal", "maquina"))
        return f"{len(estilos.ESTILOS)} estilos y etiqueta; {fuentes}"

    check("estilos de portada", estilos_test)
    if sys.platform == "win32":
        check("IMAPI2", burner.self_test)
        def bandeja_test():  # la bandeja del sistema (pystray) tiene que ir dentro del .exe
            from . import bandeja

            assert bandeja.disponible(), "pystray no se puede cargar"
            return "pystray OK"

        check("bandeja del sistema", bandeja_test)
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if ok else 1


def launch_gui() -> int:
    """Interfaz HTML (WebView2); si no está disponible, la ventana clásica."""
    try:
        from .webapp import run_web

        run_web()
    except Exception:
        from .config import config_dir

        (config_dir() / "error_interfaz.log").write_text(traceback.format_exc(), encoding="utf-8")
        from .gui import run_gui

        run_gui()
    return 0


def main(argv: list[str] | None = None) -> int:
    from . import actualizar

    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--probar-ytdlp"] and len(argv) >= 3:  # prueba de un yt-dlp descargado (actualizar.py)
        return actualizar.probar_aqui(argv[1], argv[2], argv[3:])
    actualizar.preparar()  # antes de importar yt_dlp: en el .exe, el yt-dlp más nuevo descargado (si lo hay)
    p = argparse.ArgumentParser(prog="ListaCD", description="Listas de Spotify a CD para el coche.")
    p.add_argument("url", nargs="?", help="Enlace de Spotify (lista, álbum o canción)")
    p.add_argument("--modo", choices=["audio", "mp3"], help="audio = CD de audio (por defecto), mp3 = CD de MP3")
    p.add_argument("-o", "--salida", help="Carpeta de destino")
    p.add_argument("--sin-normalizar", action="store_true", help="No igualar el volumen")
    p.add_argument("--selftest", metavar="ARCHIVO", help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    if args.selftest:
        return selftest(args.selftest)
    if not args.url:
        return launch_gui()

    from . import spotify
    from .config import Settings
    from .core import run_job

    s = Settings.load()
    if args.modo:
        s.mode = args.modo
    if args.salida:
        s.output_dir = args.salida
    if args.sin_normalizar:
        s.normalize = False

    try:
        col = spotify.fetch(args.url, s.client_id, s.client_secret)
        if col.truncated:
            print("[aviso] Solo se leyeron las primeras 100 canciones. Para la lista entera, copia sus "
                  "canciones en Spotify (Ctrl+A, Ctrl+C) y pásalas entre comillas en lugar del enlace.")
        total = len(col.tracks)

        def on_event(e):
            if e.kind == "log":
                print(e.text)
            elif e.kind == "wait" and e.seconds:
                print(f"\nYouTube ha frenado las descargas: se reanudan solas en {int(e.seconds)} s.")
            elif e.kind == "progress":
                print(f"\r{e.done}/{total}", end="", flush=True)

        res = run_job(col, s, on_event)
    except KeyboardInterrupt:
        print("\nCancelado.")
        return 130
    except Exception as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 1
    for d in res.discs:
        print(f"Disco {d.number}: {len(d.items)} canciones → {d.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
