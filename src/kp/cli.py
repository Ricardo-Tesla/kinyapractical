"""Command-line entry point. Each command is filled in by a later build step."""

from pathlib import Path

import typer

from kp import __version__
from kp.dataset import validate_dataset

app = typer.Typer(help="KinyaPractical benchmark tools.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(f"kinyapractical {__version__}")


@app.command()
def validate(
    data_dir: Path = typer.Option(Path("data"), help="Folder that holds public/ and hidden/."),
) -> None:
    """Check every dataset item against the schema and report problems by file and line."""
    report = validate_dataset(data_dir)

    if not report.files:
        typer.echo(f"No .jsonl files found in {data_dir}/public or {data_dir}/hidden yet.")
        return

    for issue in report.issues:
        typer.echo(f"ERROR {issue}")

    counts = report.counts()
    typer.echo("")
    typer.echo(f"Files checked: {len(report.files)}")
    typer.echo(f"Valid items:   {len(report.items)}")
    for (split, topic), n in sorted(counts.items()):
        typer.echo(f"  {split:<7} {topic:<16} {n}")

    if report.ok:
        typer.echo("All items valid.")
    else:
        typer.echo(f"{len(report.issues)} problem(s) found.")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
