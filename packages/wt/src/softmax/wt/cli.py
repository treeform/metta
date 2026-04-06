# ruff: noqa: F401 - imports here have side effects

# register commands
import softmax.wt.command.attach
import softmax.wt.command.create
import softmax.wt.command.destroy
import softmax.wt.command.inject_secrets
import softmax.wt.command.ls
import softmax.wt.command.start
import softmax.wt.command.stop

# typer app re-exported as entry point
from softmax.wt.app import app
