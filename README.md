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

# Improvements
1. Prepare claude to run as an MCP server (`claude mcp serve`) and automatically send the generated prompt to it using MCP protocol.
