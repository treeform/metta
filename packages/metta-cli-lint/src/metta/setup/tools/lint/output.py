import functools

from rich.console import Console


@functools.cache
def get_console() -> Console:
    return Console(soft_wrap=True)


def colorize(message: str, color: str) -> str:
    return f"[{color}]{message}[/{color}]"


def _output(color: str, message: str, **kwargs) -> None:
    get_console().print(colorize(message, color), **kwargs)


success = functools.partial(_output, "green")
info = functools.partial(_output, "blue")
warning = functools.partial(_output, "yellow")
error = functools.partial(_output, "red")
