# LLM Semantic Layer

This command line tool lets you ask questions about local data files. It registers the files as tables in Apache DataFusion, sends the table information and your question to a local Ollama model, then runs the generated SQL in DataFusion.

## Supported files

The tool registers CSV, Parquet, and Avro files. When you give it a directory, it checks files directly inside that directory. It does not search subdirectories.

## Setup

Create and activate a virtual environment, then install the pinned dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Start Ollama and download a model. The CLI uses `gemma4:12b` by default, so that model must be available locally, or choose another installed model with `--model`.

## Run

Pass one or more files or directories. The CLI asks for a question in the terminal.

```bash
python llm_semantic_layer.py resources/data/
python llm_semantic_layer.py --model llama3 resources/data/
python llm_semantic_layer.py one.csv another.parquet
```

The tool sends a request to Ollama's generate API. It sends the system instructions in the `system` field and your question in the `prompt` field. DataFusion table names and schema information are included in the system instructions.

If DataFusion cannot run the generated SQL, the CLI sends the SQL error back to the model and asks for a correction. It makes up to three attempts. Before execution, the CLI rejects statements such as `DROP`, `DELETE`, and `SHOW`.

## Configuration

Edit `config.json` to change the Ollama API endpoint or system prompt file:

```json
{
  "api_url": "http://localhost:11434/api/generate",
  "system_prompt_path": "resources/prompt/system_prompt.md"
}
```

The application reads and validates this file at startup with Pydantic.

The system prompt file is optional. If it is missing or empty, the application uses built-in instructions. In a custom system prompt, `{SCHEMA_PLACEHOLDER}` is replaced with the table names and schema information.

## Tests

Run the unit and CLI tests from the repository root:

```bash
python -m unittest discover -s tests -v
```
