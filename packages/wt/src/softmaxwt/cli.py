# ruff: noqa: F401 - imports here have side effects

# register commands
import softmaxwt.command.attach
import softmaxwt.command.create
import softmaxwt.command.destroy
import softmaxwt.command.gc
import softmaxwt.command.ls

# typer app re-exported as entry point
from softmaxwt.app import app
