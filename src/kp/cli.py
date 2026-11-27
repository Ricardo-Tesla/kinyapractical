"""Command-line entry point. Each command is filled in by a later build step."""

import typer

from kp import __version__

app = typer.Typer(help="KinyaPractical benchmark tools.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(f"kinyapractical {__version__}")


@app.command()
def validate() -> None:
    """Check dataset items against the schema (built in step 2)."""
    typer.echo("validate: not built yet (step 2)")
    raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
