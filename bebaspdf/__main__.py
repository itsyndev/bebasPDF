import sys


def main():
    # Pada build "windowed" (PyInstaller di Windows/macOS) stdout/stderr bernilai None;
    # arahkan ke devnull supaya print/logging/traceback tidak membuat program crash.
    import os
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    # Ada argumen sub-perintah CLI? Jalankan mode baris perintah.
    from bebaspdf.cli import COMMANDS, main as cli_main
    if len(sys.argv) > 1 and sys.argv[1] in COMMANDS:
        sys.exit(cli_main(sys.argv[1:]))
    from bebaspdf.gui.app import run
    sys.exit(run(sys.argv))


if __name__ == "__main__":
    main()
