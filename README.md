# The Concept: A tool that allows an LLM to "talk" to disparate data sources (CSV, Parquet, JSON) using DataFusion as the unified execution layer.

## How it works:

Currently it can read and parse a few files on multiple file formats, for example it can read and parse N files on 3 file formats (CSV, Parquet and AVRO).

* DataFusion can register multiple files as tables.

* Provide the LLM with the schema of these tables.

* The LLM generates a SQL query, and DataFusion executes it across the files without needing a full database setup.

Why it’s cool: It mimics the architecture of modern tools like Wren AI or Spice.ai. It solves the "Small Data" problem where you have 50 CSVs and want to ask, "What was the total revenue across all regions?"

Tech Stack: Python (using datafusion-python), LangChain/LlamaIndex, and any local LLM (like Llama 3 via Ollama).

## How to run it:

Run command: `python3 llm_semantic_layer.py <path_to_data>`

## Local SQL generation

Start Ollama at `http://localhost:11434` and install the model you want to use.
The CLI sends the generated prompt to `/api/generate` without an API key,
then validates and executes the returned SQL. Only your question requires input.

```bash
python3 llm_semantic_layer.py --model llama3 resources/data/
```

`--model` defaults to `llama3`; select another model already installed in Ollama
with this option. Request failures stop the CLI with an error.
