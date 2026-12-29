import re
import click
import os
import requests
from typing import List, Dict
from datafusion import SessionContext
from app_config import load_config
from pathlib import Path


CONFIG = load_config()

_DISALLOWED_STATEMENTS = re.compile(
    r'^\s*(DROP|DELETE|INSERT|UPDATE|CREATE|ALTER|TRUNCATE|EXEC|EXECUTE|GRANT|REVOKE|MERGE|SHOW)\b',
    re.IGNORECASE | re.MULTILINE,
)

def sanitize_sql(query: str) -> str:
    """Strip markdown fences and reject any non-SELECT statements."""
    # Strip markdown code fences (e.g. ```sql ... ```)
    query = re.sub(r'^```[a-zA-Z]*\n?', '', query.strip(), flags=re.MULTILINE)
    query = re.sub(r'```$', '', query.strip(), flags=re.MULTILINE)
    query = query.strip()

    if _DISALLOWED_STATEMENTS.search(query):
        raise ValueError("Only SELECT queries are permitted. Found disallowed statements.")

    return query

def get_file_info(file_path: str) -> Dict[str, str]:
    """Extracts the name, extension, and full path from a file path."""
    filename = os.path.basename(file_path)
    name, ext = os.path.splitext(filename)
    return {"name": name, "extension": ext, "path": file_path}

def get_schema_description(ctx):
    tables = list(ctx.catalog("datafusion").schema("public").table_names())
    if not tables:
        click.echo("Didn't find any tables")
        return "", []

    click.echo(f"Found tables: '{tables}'")
    schema = ctx.table(tables[0]).schema()
    return str(schema), tables

def build_system_prompt(schema: str, tables: List[str]) -> str:
    tables_list = ", ".join(tables)
    schema_definition = {
        "Tables": tables_list,
        "Schema": schema
    }
    click.echo(f"Schema definitions: {schema_definition}")

    try:
        system_prompt_path = Path(__file__).parent / CONFIG.system_prompt_path
        with open(system_prompt_path, "r", encoding="utf-8") as f:
            content = f.read()
            if content:
                click.echo(f"Using system prompt.")
                return content.replace("{SCHEMA_PLACEHOLDER}", str(schema_definition)).rstrip()
            else:
                click.echo(f"Found empty system prompt, using the default prompt.")
    except FileNotFoundError:
        click.echo(f"System Prompt file doesn't exist, using the default prompt.")

    return (
        "You are a SQL expert. Generate a valid Apache DataFusion SQL query "
        "that answers the user's question using the available tables and schema. "
        f"\n\nTables: {tables_list}\nSchema: {schema}\n\n"
        "Return only the SQL query, with no explanation."
    )

def build_prompt(schema: str, tables: List[str], user_query: str) -> str:
    """Build the user prompt containing only the user's question."""
    return user_query


def send_prompt(prompt: str, model: str = "llama3", system_prompt: str = "") -> str:
    """Generate SQL using the local Ollama server without authentication."""
    try:
        result = requests.post(
            str(CONFIG.api_url),
            json={
                "model": model,
                "system": system_prompt,
                "prompt": prompt,
                "stream": False,
            },
            timeout=180,
        )
        result.raise_for_status()
        sql = result.json()["response"]
        if not isinstance(sql, str) or not sql.strip():
            raise ValueError("Expected a non-empty SQL response.")
        return sql
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise click.ClickException(f"Local SQL generation failed: {exc}") from exc


def discover_files(paths: List[str]) -> List[Dict[str, str]]:
    """Walk the given paths and return file info for each discovered file."""
    file_data = []
    for path in paths:
        if os.path.isdir(path):
            for item in os.listdir(path):
                full_path = os.path.join(path, item)
                if os.path.isfile(full_path):
                    file_data.append(get_file_info(full_path))
        elif os.path.isfile(path):
            file_data.append(get_file_info(path))
    return file_data

_REGISTER_FNS = {
    '.csv': SessionContext.register_csv,
    '.parquet': SessionContext.register_parquet,
    '.avro': SessionContext.register_avro,
    '.multiple': SessionContext.register_listing_table
}

def register_files(ctx: SessionContext, file_data: List[Dict[str, str]]) -> None:
    """Register each discovered file with the DataFusion session context."""
    for entry in file_data:
        name, ext, path = entry['name'], entry['extension'], entry['path']
        register_fn = _REGISTER_FNS.get(ext)
        if register_fn:
            register_fn(ctx, name, path)
        else:
            click.echo(f"Found file '{name}' with unrecognized extension '{ext}'")


@click.command()
@click.option('--model', default='gemma4:12b', show_default=True, help='Local Ollama model to use.')
@click.argument('paths', nargs=-1, type=click.Path(exists=True))
def main(paths: List[str], model: str):
    """CLI to parse file names and extensions from files or directories."""
    file_data = discover_files(paths)

    for entry in file_data:
        click.echo(f"Found: {entry['name']} | Extension: {entry['extension']} | Path: {entry['path']}")

    ctx = SessionContext()
    register_files(ctx, file_data)

    schema, tables = get_schema_description(ctx)

    user_query = click.prompt("\nEnter your query")
    prompt = build_prompt(schema, tables, user_query)
    system_prompt = build_system_prompt(schema, tables)
    click.echo(f"\nPrompt:\n{prompt}")
    click.echo(f"\nSystem prompt:\n{system_prompt}")

    max_attempts = 3
    attempt = 0
    mutating_prompt = prompt
    while True:
        
        sql_query = send_prompt(mutating_prompt, model, system_prompt)
        click.echo(sql_query)

        try:
            sql_query = sanitize_sql(sql_query)
        except ValueError as e:
            click.echo(f"Error occured: {e}")
            return

        try:
            attempt = attempt + 1
            result = ctx.sql(sql_query)
            break
        except Exception as exc:
            click.echo(f"Exception occured: {exc}")
            if (attempt >= max_attempts):
                click.echo(f"Exhausted retries (max_attempts={max_attempts}, attempts={attempt}).")
                raise click.ClickException(f"SQL execution failed: {exc}") from exc

            click.echo(f"Retrying (attempts={attempt})")
            error_message = str(exc)
            mutating_prompt = (
                f"{prompt}\n\nThe previous SQL query ({sql_query}) failed with "
                f"this error: {error_message}. Please provide a corrected SQL query."
            )

    click.echo("\nResults:")
    result.show()

def send_and_apply_prompt(ctx: SessionContext, prompt: str, model: str) -> str:
    sql_query = send_prompt(prompt, model)
    
    click.echo(sql_query)

    try:
        sql_query = sanitize_sql(sql_query)
    except ValueError as e:
        click.echo(f"Error: {e}")
        return

    try:
        result = ctx.sql(sql_query)
        return result
    except Exception as exc:
        click.echo(f"Exception: {exc}")
        raise click.ClickException(f"SQL execution failed: {exc}") from exc


if __name__ == "__main__":
    main()
