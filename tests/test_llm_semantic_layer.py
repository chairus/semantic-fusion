import os
import unittest
from unittest.mock import patch
import requests
from click import ClickException
from click.testing import CliRunner
from datafusion import SessionContext
from app_config import load_config
from llm_semantic_layer import (
    main,
    send_prompt,
    discover_files,
    register_files,
    get_file_info,
    get_schema_description,
    build_prompt,
    build_system_prompt,
    sanitize_sql,
)
import logging


logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger(__name__)


class TestGetFileInfo(unittest.TestCase):
    def test_csv_file(self):
        info = get_file_info("/some/path/data.csv")
        self.assertEqual(info["name"], "data")
        self.assertEqual(info["extension"], ".csv")
        self.assertEqual(info["path"], "/some/path/data.csv")

    def test_no_extension(self):
        info = get_file_info("/tmp/Makefile")
        self.assertEqual(info["name"], "Makefile")
        self.assertEqual(info["extension"], "")


class TestDiscoverFiles(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_discover_individual_files(self):
        with self.runner.isolated_filesystem():
            open("a.csv", "w").close()
            open("b.parquet", "w").close()
            result = discover_files(["a.csv", "b.parquet"])
            names = [f["name"] for f in result]
            self.assertIn("a", names)
            self.assertIn("b", names)

    def test_discover_directory(self):
        with self.runner.isolated_filesystem():
            os.mkdir("data")
            open("data/x.csv", "w").close()
            open("data/y.json", "w").close()
            result = discover_files(["data"])
            names = [f["name"] for f in result]
            self.assertIn("x", names)
            self.assertIn("y", names)

    def test_discover_nonexistent_path(self):
        result = discover_files(["/nonexistent/path"])
        self.assertEqual(result, [])


class TestRegisterFiles(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_register_csv(self):
        with self.runner.isolated_filesystem():
            with open("test.csv", "w") as f:
                f.write("id,name\n1,alice\n2,bob\n")
            ctx = SessionContext()
            file_data = [{"name": "test", "extension": ".csv", "path": "test.csv"}]
            register_files(ctx, file_data)
            tables = list(ctx.catalog("datafusion").schema("public").table_names())
            self.assertIn("test", tables)

    def test_unrecognized_extension(self):
        with self.runner.isolated_filesystem():
            open("notes.txt", "w").close()
            ctx = SessionContext()
            file_data = [{"name": "notes", "extension": ".txt", "path": "notes.txt"}]
            # Should not raise, just prints a message
            register_files(ctx, file_data)
            tables = list(ctx.catalog("datafusion").schema("public").table_names())
            self.assertNotIn("notes", tables)


class TestGetSchemaDescription(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_with_registered_table(self):
        with self.runner.isolated_filesystem():
            with open("people.csv", "w") as f:
                f.write("id,name,age\n1,alice,30\n")
            ctx = SessionContext()
            ctx.register_csv("people", "people.csv")
            schema, tables = get_schema_description(ctx)
            self.assertIn("people", tables)
            self.assertIn("id", schema)

    def test_empty_context(self):
        ctx = SessionContext()
        schema, tables = get_schema_description(ctx)
        self.assertEqual(schema, "")
        self.assertEqual(tables, [])


class TestBuildPrompt(unittest.TestCase):
    def test_prompt_contains_query(self):
        prompt = build_prompt("id: Int64, name: Utf8", ["users"], "show all users")
        self.assertIn("show all users", prompt)
        self.assertNotIn("Tables:", prompt)
        self.assertNotIn("Schema:", prompt)


class TestSanitizeSql(unittest.TestCase):
    def test_valid_select(self):
        result = sanitize_sql("SELECT * FROM users")
        self.assertEqual(result, "SELECT * FROM users")

    def test_strips_markdown_fences(self):
        result = sanitize_sql("```sql\nSELECT 1\n```")
        self.assertEqual(result, "SELECT 1")

    def test_rejects_drop(self):
        with self.assertRaises(ValueError):
            sanitize_sql("DROP TABLE users")

    def test_rejects_delete(self):
        with self.assertRaises(ValueError):
            sanitize_sql("DELETE FROM users")

    def test_rejects_non_select(self):
        with self.assertRaises(ValueError):
            sanitize_sql("SHOW TABLES")


class TestSendPrompt(unittest.TestCase):
    @patch("llm_semantic_layer.requests.post")
    def test_local_generation(self, post):
        post.return_value.json.return_value = {"response": "SELECT 1"}
        self.assertEqual(send_prompt("question", "local-model", "system instructions"), "SELECT 1")
        post.assert_called_once_with(
            str(load_config().api_url),
            json={
                "model": "local-model",
                "system": "system instructions",
                "prompt": "question",
                "stream": False,
            },
            timeout=180,
        )
        post.return_value.raise_for_status.assert_called_once()

    @patch("llm_semantic_layer.requests.post")
    def test_invalid_response(self, post):
        for payload in ({}, {"response": ""}, {"response": None}):
            post.return_value.json.return_value = payload
            with self.assertRaisesRegex(ClickException, "Local SQL generation failed"):
                send_prompt("question")

    @patch("llm_semantic_layer.requests.post")
    def test_connection_failure(self, post):
        post.side_effect = requests.ConnectionError("unavailable")
        with self.assertRaisesRegex(ClickException, "Local SQL generation failed"):
            send_prompt("question")


class TestCLIIntegration(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        self.generation = patch("llm_semantic_layer.send_prompt", return_value="SELECT 1")
        self.send_prompt = self.generation.start()
        self.addCleanup(self.generation.stop)

    def test_sql_errors_are_reported(self):
        """Report real DataFusion parsing and planning errors as CLI errors."""
        cases = (
            ("invalid_sql", "SELECT * FROM", "ParserError"),
            ("missing_table", "SELECT * FROM missing_table", "missing_table"),
        )
        for name, query, expected_detail in cases:
            with self.subTest(name=name), self.runner.isolated_filesystem():
                self.send_prompt.return_value = query
                result = self.runner.invoke(main, [], input="show data\n")

                # Uncomment to inspect the output.
                # log.error("Output: %s", result.output)
                
                self.assertEqual(result.exit_code, 1)
                self.assertIn("Error: SQL execution failed:", result.output)
                self.assertIn(expected_detail, result.output)
                self.assertNotIn("Results:", result.output)
                self.assertNotIn("Traceback", result.output)
                self.assertIsInstance(result.exception, SystemExit)

    def test_failed_sql_is_regenerated_and_retried(self):
        """Feed the execution error back to the model and execute its correction."""
        self.send_prompt.side_effect = [
            "SELECT * FROM missing_table",
            "SELECT 1",
        ]

        result = self.runner.invoke(main, [], input="show data\n")

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.send_prompt.call_count, 2)
        retry_prompt = self.send_prompt.call_args_list[1].args[0]
        self.assertIn("show data", retry_prompt)
        self.assertIn("SELECT * FROM missing_table", retry_prompt)
        self.assertIn("You are an expert Data Engineer", self.send_prompt.call_args_list[1].args[2])
        self.assertIn("failed with this error", retry_prompt)
        self.assertIn("Retrying (attempts=1)", result.output)
        self.assertIn("Results:", result.output)

    def test_process_files(self):
        """Test processing individual files with prompted input."""
        with self.runner.isolated_filesystem():
            with open("file1.txt", "w") as f:
                f.write("content")
            with open("file2.py", "w") as f:
                f.write("content")

            # Only the natural-language question is entered manually
            result = self.runner.invoke(
                main,
                ["file1.txt", "file2.py"],
                input="show all data\n",
            )

            self.assertEqual(result.exit_code, 0, result.output)
            self.send_prompt.assert_called_once()
            self.assertNotIn("Enter the SQL query", result.output)
            self.assertIn("Results:", result.output)
            self.assertIn("Found: file1 | Extension: .txt", result.output)
            self.assertIn("Found: file2 | Extension: .py", result.output)

    def test_process_directory(self):
        """Test processing all files within a directory."""
        with self.runner.isolated_filesystem():
            os.mkdir("my_folder")
            with open("my_folder/test_file.csv", "w") as f:
                f.write("id,name\n1,alice\n")
            with open("my_folder/another_file.json", "w") as f:
                f.write("{}")

            result = self.runner.invoke(
                main,
                ["./my_folder"],
                input="show data\n",
            )

            self.assertIn("Found: test_file | Extension: .csv | Path: ", result.output)
            self.assertIn("my_folder/test_file.csv", result.output)
            self.assertIn(
                "Found: another_file | Extension: .json | Path: ", result.output
            )
            self.assertIn("my_folder/another_file.json", result.output)

class TestSystemPrompt(unittest.TestCase):
    def test_no_system_prompt_file_exists(self):
        """Test when no system prompt file exists."""
        with CliRunner().isolated_filesystem():
            prompt_path = os.path.abspath("resources/prompt/system_prompt.md")
            with patch("llm_semantic_layer.CONFIG.system_prompt_path", prompt_path):
                system_prompt = build_system_prompt("id: Int64", ["users"])

        self.assertIn("You are a SQL expert", system_prompt)
        self.assertIn("Tables: users", system_prompt)
        self.assertIn("Schema: id: Int64", system_prompt)

    def test_empty_system_prompt(self):
        """Test for empty system prompt."""
        with CliRunner().isolated_filesystem():
            os.makedirs("resources/prompt")
            with open("resources/prompt/system_prompt.md", "w", encoding="utf-8"):
                pass
            prompt_path = os.path.abspath("resources/prompt/system_prompt.md")
            with patch("llm_semantic_layer.CONFIG.system_prompt_path", prompt_path):
                system_prompt = build_system_prompt("id: Int64", ["users"])

        self.assertIn("You are a SQL expert", system_prompt)
        self.assertIn("Tables: users", system_prompt)
        self.assertIn("Schema: id: Int64", system_prompt)

    def test_non_empty_system_prompt(self):
        """Test for non-empty system prompt."""
        with CliRunner().isolated_filesystem():
            os.makedirs("resources/prompt")
            with open("resources/prompt/system_prompt.md", "w", encoding="utf-8") as system_prompt:
                system_prompt.write("Custom instructions\n{SCHEMA_PLACEHOLDER}")
            prompt_path = os.path.abspath("resources/prompt/system_prompt.md")
            with patch("llm_semantic_layer.CONFIG.system_prompt_path", prompt_path):
                system_prompt = build_system_prompt("id: Int64", ["users"])

        self.assertIn("Custom instructions", system_prompt)
        self.assertIn("'Tables': 'users'", system_prompt)
        self.assertIn("'Schema': 'id: Int64'", system_prompt)
        self.assertNotIn("Write a DataFusion SQL query", system_prompt)

    def test_user_question_is_in_prompt(self):
        prompt = build_prompt("id: Int64", ["users"], "list users")
        self.assertEqual(prompt, "list users")

if __name__ == "__main__":
    unittest.main()
