import sys


def _attach_console() -> None:
    """The .exe has no console; borrow the one it was started from, if any."""
    if sys.platform != "win32" or sys.stdout is not None:
        return
    import ctypes

    if ctypes.windll.kernel32.AttachConsole(-1):
        sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        sys.stderr = sys.stdout


def main() -> int:
    if len(sys.argv) > 1:
        _attach_console()
        from .cli import main as cli_main

        return cli_main(sys.argv[1:])
    from .gui import main as gui_main

    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
