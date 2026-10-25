# Repository Guidelines

## Project Structure & Module Organization

`llm_semantic_layer.py` contains the Click CLI, file discovery, DataFusion table registration, schema extraction, prompt construction, and SQL execution. Supported data formats are CSV, Parquet, and Avro; directory discovery examines immediate files only. `tests/test_llm_semantic_layer.py` contains unit and CLI integration tests. `resources/data/` holds ten financial CSV samples for manual exploration. Dependencies are pinned in `requirements.txt`; consult `README.md` and `CLAUDE.md` for additional context.

## Build, Test, and Development Commands

Run commands from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python llm_semantic_layer.py resources/data/
python -m unittest discover -s tests -v
```

The first three commands prepare the environment. The CLI registers data files, prompts for a natural-language question, then accepts SQL for execution. It also accepts multiple file or directory arguments. Automated prompt submission through `send_prompt()` is currently disabled in the CLI. No separate build step is configured.

Run a focused test with:

```bash
python -m unittest discover -s tests -k TestBuildPrompt -v
```

## Coding Style & Naming Conventions

Use four-space indentation, `snake_case` for functions and variables, `PascalCase` for test classes, and uppercase names for module constants. Follow the existing function-based organization and add type annotations and concise docstrings when changing helpers. Keep file discovery, registration, prompting, and execution responsibilities separate. No formatter or linter is configured; avoid unrelated formatting changes.

## Testing Guidelines

Tests use Python's `unittest` and Click's `CliRunner`. Name test files `test_*.py` and methods `test_*`. Create temporary fixtures with `CliRunner.isolated_filesystem()` rather than altering sample data. Cover changed helper behavior and CLI input/output, including unsupported extensions and SQL validation. No coverage threshold is configured. Run the suite before submitting changes and report failures explicitly.

## Commit & Pull Request Guidelines

This checkout has no Git metadata, so existing commit conventions cannot be verified. Use concise, imperative commit subjects describing the change. Pull requests should explain the behavior change, link relevant issues, and include test commands and results. For CLI changes, provide representative input/output; document dependency or supported-format changes.
