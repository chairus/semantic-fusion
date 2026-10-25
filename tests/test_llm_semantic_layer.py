import os
import unittest
from click.testing import CliRunner
from datafusion import SessionContext
from llm_semantic_layer import (
    main,
    discover_files,
    register_files,
    get_file_info,
    get_schema_description,
    build_prompt,
    sanitize_sql,
)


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
        self.assertIn("users", prompt)
        self.assertIn("id: Int64", prompt)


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


class TestCLIIntegration(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_process_files(self):
        """Test processing individual files with prompted input."""
        with self.runner.isolated_filesystem():
            with open("file1.txt", "w") as f:
                f.write("content")
            with open("file2.py", "w") as f:
                f.write("content")

            # Provide input for the two click.prompt() calls
            result = self.runner.invoke(
                main,
                ["file1.txt", "file2.py"],
                input="show all data\nSELECT 1\n",
            )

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
                input="show data\nSELECT * FROM test_file\n",
            )

            self.assertIn("Found: test_file | Extension: .csv | Path: ", result.output)
            self.assertIn("my_folder/test_file.csv", result.output)
            self.assertIn(
                "Found: another_file | Extension: .json | Path: ", result.output
            )
            self.assertIn("my_folder/another_file.json", result.output)


if __name__ == "__main__":
    unittest.main()
