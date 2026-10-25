# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

**Setup:**
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Run:**
```bash
python llm_semantic_layer.py <path> [<path2> ...]
# e.g., process a directory:
python llm_semantic_layer.py resources/data/
```

**Test:**
```bash
python -m unittest tests/test_llm_semantic_layer.py
# Run a single test:
python -m unittest tests.test_llm_semantic_layer.TestLLMSemanticLayer.test_process_files
```

## Architecture

This is a single-module CLI tool (`llm_semantic_layer.py`) that acts as a semantic layer between raw data files and LLMs by:

1. Accepting file or directory paths as CLI arguments (via Click)
2. Registering discovered files with an Apache DataFusion `SessionContext` based on extension (`.csv`, `.parquet`, `.avro`)
3. Extracting schema information from registered tables using `get_schema_description()`, which queries `ctx.tables()` and formats column metadata
4. Printing catalog/schema info intended to be fed into an LLM as context

**Data flow:** `paths → file discovery → get_file_info() → DataFusion registration → schema extraction → stdout`

The `resources/data/` directory contains 10 CSV files of financial transaction data (columns: `transaction_id`, `transaction_date`, `symbol`, `transaction_type`, `quantity`, `price`, `total_amount`, `user_id`) used for development and manual testing.

Tests use Click's `CliRunner` with isolated filesystems — they don't use the real `resources/data/` files.