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
from kp.cache import Cache
from kp.providers import Provider, ProviderError, RateLimited, available_models, load_models
from kp.runner import run as run_models
from kp.report import build_report, results_csv
from kp.schema import Score, ScoreMethod
from kp.scoring.auto import score_item
from kp.scoring.human import agreement, grade_one, pick_regrade, to_grade
from kp.scoring.store import REGRADES, human_scores, load_responses, load_scores, save_scores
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


def _load_env() -> None:
    from dotenv import load_dotenv
    load_dotenv(Path(".env"))


@app.command()
def models(
    config: Path = typer.Option(Path("config/models.yaml"), help="Model list."),
    check: bool = typer.Option(False, "--check", help="Send one tiny test message to each model."),
    available: bool = typer.Option(False, "--available", help="List the model names each provider offers now."),
) -> None:
    """List configured models, show which keys are set, and optionally test each one."""
    _load_env()
    if available:
        seen = set()
        for cfg in load_models(config):
            if cfg.provider in seen:
                continue
            seen.add(cfg.provider)
            typer.echo(f"\n== {cfg.provider} ==")
            try:
                names = available_models(cfg)
                typer.echo("\n".join(f"  {n}" for n in names) if names else "  (none returned)")
            except ProviderError as e:
                typer.echo(f"  could not list: {str(e)[:200]}")
        return
    for cfg in load_models(config):
        key = "no key needed" if not cfg.key_env else (f"{cfg.key_env} set" if cfg.api_key() else f"{cfg.key_env} MISSING")
        line = f"{cfg.id:<22} {cfg.provider:<11} {cfg.model:<40} {key}"
        if check:
            try:
                a = Provider(cfg, timeout=300 if cfg.provider == "ollama" else 120).ask("Reply with one word.", "Muraho", {"max_tokens": 20, "temperature": 0})
                line += f"  -> OK ({a.latency_ms} ms)"
            except RateLimited:
                line += "  -> rate limited (key works; try later)"
            except ProviderError as e:
                line += f"  -> FAILED: {str(e)[:400]}"
        typer.echo(line)


@app.command("run")
def run_cmd(
    run_id: str = typer.Option(..., "--run-id", help="Name of this run, e.g. pilot-01. Reuse it to resume."),
    model_ids: str = typer.Option("all", "--models", help="Comma-separated model ids, or 'all'."),
    split: Split = typer.Option(Split.public, help="public or hidden."),
    limit: int = typer.Option(0, help="Only the first N items (0 = all)."),
    data_dir: Path = typer.Option(Path("data")),
    config: Path = typer.Option(Path("config/models.yaml")),
    prompt_file: Path = typer.Option(Path("config/prompts/system_v1.txt")),
    cache_path: Path = typer.Option(Path("cache/responses.sqlite")),
    runs_dir: Path = typer.Option(Path("runs")),
) -> None:
    """Send items to models and save the answers. Safe to stop and rerun: answers are cached."""
    _load_env()
    report = validate_dataset(data_dir)
    if not report.ok:
        typer.echo("The dataset has problems. Run `kp validate` and fix them first.")
        raise typer.Exit(code=1)
    items = [i for i in report.items if i.split is split]
    if limit:
        items = items[:limit]
    all_models = load_models(config)
    if model_ids != "all":
        wanted = [m.strip() for m in model_ids.split(",") if m.strip()]
        unknown = [w for w in wanted if w not in {m.id for m in all_models}]
        if unknown:
            typer.echo(f"Unknown model id(s): {', '.join(unknown)}. See `kp models`.")
            raise typer.Exit(code=1)
        chosen = [m for m in all_models if m.id in wanted]
    else:
        chosen = all_models
    if not items or not chosen:
        typer.echo("Nothing to run.")
        raise typer.Exit(code=1)

    typer.echo(f"Run {run_id}: {len(items)} items x {len(chosen)} models")
    cache = Cache(cache_path)
    try:
        result = run_models(items, chosen, run_id, runs_dir, cache,
                            prompt_file.read_text(encoding="utf-8").strip(), log=typer.echo)
    except ValueError as e:
        typer.echo(str(e))
        raise typer.Exit(code=1)
    finally:
        cache.close()

    typer.echo("\nSummary")
    for s in result.summaries:
        done = s.cached + s.called
        typer.echo(f"  {s.model:<22} {done}/{len(items)} answered  (new {s.called}, cached {s.cached}, failed {s.failed})")
        if s.stopped_reason:
            typer.echo(f"  {'':<22} stopped: {s.stopped_reason}")
    typer.echo(f"\nSaved to {result.responses_path.as_posix()}")


def _run_context(run_id: str, runs_dir: Path, data_dir: Path):
    run_dir = runs_dir / run_id
    try:
        responses = load_responses(run_dir)
    except FileNotFoundError as e:
        typer.echo(str(e))
        raise typer.Exit(code=1)
    report = validate_dataset(data_dir)
    wanted = {r.item_id for r in responses}
    items = {i.id: i for i in report.items if i.id in wanted}
    return run_dir, responses, items


@app.command()
def score(
    run_id: str = typer.Option(..., "--run-id"),
    runs_dir: Path = typer.Option(Path("runs")),
    data_dir: Path = typer.Option(Path("data")),
) -> None:
    """Score every exact answer automatically. Human grades already saved are kept."""
    from datetime import datetime, timezone
    run_dir, responses, items = _run_context(run_id, runs_dir, data_dir)
    now = datetime.now(timezone.utc)
    auto, right, wrong = [], 0, 0
    for r in responses:
        it = items.get(r.item_id)
        if r.status.value != "ok" or it is None or it.answer_type.value == "open":
            continue
        res = score_item(it, r.output_text or "")
        auto.append(Score(item_id=it.id, model=r.model, method=ScoreMethod.auto_exact,
                          points=1 if res.correct else 0, max_points=1,
                          error_tags=[res.tag] if res.tag else [], grader="auto", graded_at=now, note=res.note))
        right, wrong = right + res.correct, wrong + (not res.correct)
    save_scores(run_dir, auto + human_scores(load_scores(run_dir)))
    typer.echo(f"Scored {len(auto)} exact answers: {right} correct, {wrong} wrong.")
    typer.echo(f"Next: `kp grade --run-id {run_id}` for the open answers, then `kp report --run-id {run_id}`.")


@app.command()
def grade(
    run_id: str = typer.Option(..., "--run-id"),
    grader: str = typer.Option("richard", help="Your name, saved with each grade."),
    runs_dir: Path = typer.Option(Path("runs")),
    data_dir: Path = typer.Option(Path("data")),
) -> None:
    """Grade open answers one by one against the rubric, with model names hidden. Stop any time with q."""
    run_dir, responses, items = _run_context(run_id, runs_dir, data_dir)
    scores = load_scores(run_dir)
    done = {(s.item_id, s.model) for s in human_scores(scores)}
    todo = to_grade(items, responses, done)
    if not todo:
        typer.echo("Nothing left to grade.")
        return
    typer.echo(f"{len(todo)} open answers to grade. Each is saved as soon as you finish it.")
    graded = 0
    try:
        for n, r in enumerate(todo, start=1):
            typer.echo(f"\n[{n}/{len(todo)}]")
            s = grade_one(items[r.item_id], r, ask=lambda q: input(q), show=typer.echo, grader=grader)
            if s is None:
                typer.echo("Skipped.")
                continue
            scores.append(s)
            save_scores(run_dir, scores)
            graded += 1
            typer.echo(f"Saved: {s.points:g}/{s.max_points:g}")
    except (KeyboardInterrupt, EOFError):
        typer.echo("\nStopped. Your grades so far are saved; run the same command to continue.")
    typer.echo(f"Graded {graded} this session.")


@app.command()
def regrade(
    run_id: str = typer.Option(..., "--run-id"),
    fraction: float = typer.Option(0.1, help="Share of graded open answers to grade again (0.1 = 10%)."),
    grader: str = typer.Option("richard", help="Your name (or a second grader's name)."),
    seed: int = typer.Option(11, help="Fixes which answers are picked, so a session can be continued."),
    runs_dir: Path = typer.Option(Path("runs")),
    data_dir: Path = typer.Option(Path("data")),
) -> None:
    """Grade a random sample of open answers again, blind, to measure how consistent the grading is.

    Do this about a week after the first grading, or ask a second native speaker. The first grades
    are not shown. Second grades go to regrades.jsonl and never change the results."""
    run_dir, responses, items = _run_context(run_id, runs_dir, data_dir)
    first = human_scores(load_scores(run_dir))
    if not first:
        typer.echo(f"No graded open answers yet. Run `kp grade --run-id {run_id}` first.")
        raise typer.Exit(code=1)
    sample = pick_regrade(first, fraction, seed)
    second = load_scores(run_dir, REGRADES)
    done = {(s.item_id, s.model) for s in second}
    by_key = {(r.item_id, r.model): r for r in responses}
    todo = [k for k in sample if k not in done and k in by_key]
    typer.echo(f"Sample: {len(sample)} of {len(first)} graded answers ({fraction:.0%}). {len(todo)} left to regrade.")
    try:
        for n, key in enumerate(todo, start=1):
            typer.echo(f"\n[{n}/{len(todo)}]")
            s = grade_one(items[key[0]], by_key[key], ask=lambda q: input(q), show=typer.echo, grader=grader)
            if s is None:
                typer.echo("Skipped.")
                continue
            second.append(s)
            save_scores(run_dir, second, REGRADES)
    except (KeyboardInterrupt, EOFError):
        typer.echo("\nStopped. Your regrades so far are saved; run the same command to continue.")
    a = agreement(first, second)
    if a.answers:
        kappa = f"{a.kappa:.2f}" if a.kappa is not None else "n/a"
        typer.echo(f"\nAgreement on {a.answers} answers: {a.criteria_same}/{a.criteria} criteria the same "
                   f"({a.criteria_rate:.0%}), Cohen's kappa {kappa}, average difference {a.mean_abs_diff:.2f} points.")
        typer.echo(f"Run `kp report --run-id {run_id}` to add this to the report.")


@app.command()
def export(
    out: Path = typer.Option(Path("dist/huggingface"), help="Folder to write; upload its contents to Hugging Face."),
    data_dir: Path = typer.Option(Path("data")),
    datasheet: Path = typer.Option(Path("DATASHEET.md")),
) -> None:
    """Build the Hugging Face dataset folder from the PUBLIC questions only, with the datasheet as its card.

    Also refreshes the counts table in DATASHEET.md."""
    from kp.export import ExportError, build_card, export as do_export, stats_table
    try:
        items = do_export(data_dir, datasheet, out)
    except ExportError as e:
        typer.echo(f"Export stopped: {e}")
        raise typer.Exit(code=1)
    sheet = datasheet.read_text(encoding="utf-8")
    start, end = "<!-- stats:start -->", "<!-- stats:end -->"
    before, rest = sheet.split(start, 1)
    datasheet.write_text(before + start + "\n" + stats_table(items) + "\n" + end + rest.split(end, 1)[1], encoding="utf-8")
    typer.echo(f"Exported {len(items)} public questions to {out.as_posix()}/ (data/test.jsonl and README.md).")
    typer.echo("The hidden set was not read. Next: upload this folder to a new Hugging Face dataset (see README).")


@app.command()
def reproduce(
    runs_dir: Path = typer.Option(Path("runs")),
    data_dir: Path = typer.Option(Path("data")),
) -> None:
    """Check the data and rebuild every saved run's report from its saved files. No API calls, no keys needed.

    Automatic scores are recomputed and compared with the saved ones, so a change in the scoring
    code that would change published results is caught."""
    data = validate_dataset(data_dir)
    if not data.ok:
        for issue in data.issues:
            typer.echo(f"ERROR {issue}")
        raise typer.Exit(code=1)
    typer.echo(f"Dataset: {len(data.items)} valid items.")
    runs = sorted(p.parent for p in runs_dir.glob("*/responses.jsonl"))
    if not runs:
        typer.echo(f"No saved runs in {runs_dir.as_posix()}/.")
        return
    mismatches = 0
    for run_dir in runs:
        run_id = run_dir.name
        _, responses, items = _run_context(run_id, runs_dir, data_dir)
        missing = {r.item_id for r in responses} - set(items)
        scores = load_scores(run_dir)
        saved = {(s.item_id, s.model): s.points for s in scores if s.method is ScoreMethod.auto_exact}
        differ = []
        for r in responses:
            it = items.get(r.item_id)
            key = (r.item_id, r.model)
            if r.status.value != "ok" or it is None or it.answer_type is AnswerType.open or key not in saved:
                continue
            if (1 if score_item(it, r.output_text or "").correct else 0) != saved[key]:
                differ.append(f"{r.item_id}/{r.model}")
        text = build_report(run_id, items, responses, scores, regrades=load_scores(run_dir, REGRADES))
        (run_dir / "report.md").write_text(text, encoding="utf-8")
        (run_dir / "results.csv").write_text(results_csv(items, responses, scores), encoding="utf-8")
        status = "auto scores match" if not differ else f"{len(differ)} auto score(s) differ: {', '.join(differ[:5])}"
        if missing:
            status += f"; {len(missing)} item(s) not in this copy of the data (hidden set?)"
        typer.echo(f"{run_id}: report rebuilt, {status}.")
        mismatches += len(differ)
    if mismatches:
        typer.echo("Saved scores no longer match the scoring code. Rerun `kp score` for those runs if the change is intended.")
        raise typer.Exit(code=1)


@app.command()
def report(
    run_id: str = typer.Option(..., "--run-id"),
    runs_dir: Path = typer.Option(Path("runs")),
    data_dir: Path = typer.Option(Path("data")),
) -> None:
    """Write runs/<run-id>/report.md and results.csv with scores per model and every wrong answer."""
    run_dir, responses, items = _run_context(run_id, runs_dir, data_dir)
    scores = load_scores(run_dir)
    text = build_report(run_id, items, responses, scores, regrades=load_scores(run_dir, REGRADES))
    (run_dir / "report.md").write_text(text, encoding="utf-8")
    (run_dir / "results.csv").write_text(results_csv(items, responses, scores), encoding="utf-8")
    typer.echo(text)
    typer.echo(f"Saved to {(run_dir / 'report.md').as_posix()} and {(run_dir / 'results.csv').as_posix()}")


if __name__ == "__main__":
    app()
