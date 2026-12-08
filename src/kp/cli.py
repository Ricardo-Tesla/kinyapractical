"""Command-line entry point. Each command is filled in by a later build step."""

import json
from datetime import date
from pathlib import Path

import typer
from pydantic import ValidationError

from kp import __version__
from kp.authoring import append_item, next_id
from kp.dataset import validate_dataset
from kp.importer import import_file
from kp.schema import AnswerType, Item, Split, TaskType, Topic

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


def _pick(label: str, options: list[str]) -> str:
    typer.echo(f"\n{label}:")
    for n, opt in enumerate(options, start=1):
        typer.echo(f"  {n}. {opt}")
    choice = _ask_int("Number", 1, len(options))
    return options[choice - 1]


def _ask_int(label: str, lo: int, hi: int) -> int:
    while True:
        raw = typer.prompt(f"{label} ({lo}-{hi})").strip()
        if raw.isdigit() and lo <= int(raw) <= hi:
            return int(raw)
        typer.echo(f"Please type a whole number from {lo} to {hi}.")


def _ask_text(label: str) -> str:
    return typer.prompt(label).strip()


def _split_list(raw: str) -> list[str]:
    return [p.strip() for p in raw.split("|") if p.strip()]


@app.command()
def new(
    data_dir: Path = typer.Option(Path("data"), help="Folder that holds public/ and hidden/."),
    split: Split = typer.Option(Split.public, help="public or hidden."),
) -> None:
    """Write a new item step by step; it is validated before it is saved."""
    topic = Topic(_pick("Topic", [t.value for t in Topic]))
    item_id = next_id(data_dir, topic)
    typer.echo(f"\nNew item id: {item_id}")
    task_type = _pick("Task type", [t.value for t in TaskType])
    answer_type = AnswerType(_pick("Answer type", [a.value for a in AnswerType]))

    prompt_rw = _ask_text("\nQuestion in Kinyarwanda")
    prompt_en = _ask_text("Same question in English (for reviewers)")

    gold: dict = {}
    rubric: list[dict] = []
    notes = ""
    if answer_type is AnswerType.exact_number:
        gold["value"] = typer.prompt("Correct number (digits only, e.g. 1500)", type=float)
        unit = typer.prompt("Unit, e.g. RWF, kg, litres (Enter for none)", default="", show_default=False).strip()
        if unit:
            gold["unit"] = unit
        gold["tolerance"] = typer.prompt("Allowed difference (0 = must be exact)", type=float, default=0.0)
    elif answer_type is AnswerType.exact_text:
        gold["accepted"] = _split_list(_ask_text("Accepted answers, separated by |  (e.g. Irembo | irembo.gov.rw)"))
    elif answer_type is AnswerType.choice:
        gold["options"] = _split_list(_ask_text("Options as shown in the question, separated by |"))
        for n, opt in enumerate(gold["options"], start=1):
            typer.echo(f"  {n}. {opt}")
        if gold["options"]:
            idx = _ask_int("Number of the correct option", 1, len(gold["options"]))
            gold["correct"] = gold["options"][idx - 1]
    else:
        ref = typer.prompt("Model answer, any language (Enter to skip)", default="", show_default=False).strip()
        if ref:
            gold["reference"] = ref
        count = _ask_int("How many rubric criteria", 2, 5)
        for n in range(1, count + 1):
            typer.echo(f"\nCriterion {n}")
            rubric.append({
                "name": _ask_text("  Short name, e.g. correct_steps"),
                "description": _ask_text("  What earns the points"),
                "points": _ask_int("  Points", 1, 5),
            })
        notes = typer.prompt(
            "\nGrading notes: good extras and what to mark down (Enter to skip)",
            default="", show_default=False,
        ).strip()

    source = _ask_text("\nSource: a link, or the working that proves the answer")
    valid_as_of = typer.prompt("Facts checked on (YYYY-MM-DD)", default=date.today().isoformat())

    data = {
        "id": item_id, "topic": topic.value, "task_type": task_type, "prompt_rw": prompt_rw,
        "prompt_en": prompt_en, "answer_type": answer_type.value, "gold": gold, "rubric": rubric,
        "source": source, "grading_notes": (notes or None) if answer_type is AnswerType.open else None,
        "valid_as_of": valid_as_of, "split": split.value, "version": "0.1",
    }
    try:
        item = Item.model_validate(data)
    except ValidationError as e:
        typer.echo("\nNot saved. Problems:")
        for err in e.errors():
            typer.echo(f"  - {err['msg'].removeprefix('Value error, ')}")
        raise typer.Exit(code=1)

    typer.echo("\n" + json.dumps(item.model_dump(mode="json", exclude_none=True), ensure_ascii=False, indent=2))
    if not typer.confirm("Save this item?", default=True):
        typer.echo("Not saved.")
        raise typer.Exit(code=1)
    path = append_item(data_dir, item)
    typer.echo(f"Saved {item.id} to {path.as_posix()}")


@app.command("import")
def import_cmd(
    file: Path = typer.Argument(..., help="YAML or JSON file with a list of draft items."),
    data_dir: Path = typer.Option(Path("data"), help="Folder that holds public/ and hidden/."),
    check: bool = typer.Option(False, "--check", help="Only validate; save nothing."),
) -> None:
    """Import a batch of draft items. Nothing is saved unless every draft is valid."""
    try:
        items, problems = import_file(file, data_dir, dry_run=check)
    except (ValueError, OSError) as e:
        typer.echo(f"Could not read {file}: {e}")
        raise typer.Exit(code=1)
    except Exception as e:  # malformed YAML/JSON
        typer.echo(f"Could not parse {file}: {e}")
        raise typer.Exit(code=1)

    if problems:
        for p in problems:
            typer.echo(f"ERROR {p}")
        typer.echo(f"\nNothing saved. {len(problems)} problem(s) to fix.")
        raise typer.Exit(code=1)

    verb = "Valid, would save" if check else "Saved"
    for it in items:
        typer.echo(f"{verb} {it.id}  {it.topic.value:<16} {it.answer_type.value}")
    typer.echo(f"\n{verb} {len(items)} item(s).")


if __name__ == "__main__":
    app()
