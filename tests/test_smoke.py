"""Tests of the package and real explicit call path."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from scientificflow.demo import demo_input, run_demo
from scientificflow.function_library import add, multiply
from scientificflow.graph_runtime import invoke_once


ROOT = Path(__file__).resolve().parents[1]


class SmokeTests(unittest.TestCase):
    def test_actual_workflow_calls_each_function_once(self):
        with patch("scientificflow.graph_runtime.invoke_once", wraps=invoke_once) as calls:
            self.assertEqual(run_demo(), {"add": 5, "multiply": 20})
            self.assertEqual(calls.call_count, 5)
            for call, value in zip(calls.call_args_list[:3], (2, 3, 4)):
                self.assertEqual(call.args, (demo_input,))
                self.assertEqual(call.kwargs, {"value": value})
            self.assertEqual(calls.call_args_list[3].args, (add,))
            self.assertEqual(calls.call_args_list[3].kwargs, {"left": 2, "right": 3})
            self.assertEqual(calls.call_args_list[4].args, (multiply,))
            self.assertEqual(calls.call_args_list[4].kwargs, {"value": 5, "factor": 4})

    def test_invoke_once_passes_named_arguments_and_real_value(self):
        calls = []

        def digits(tens: int, ones: int) -> int:
            calls.append((tens, ones))
            return tens * 10 + ones

        self.assertEqual(invoke_once(digits, ones=3, tens=2), 23)
        self.assertEqual(calls, [(2, 3)])

    def test_invoke_once_does_not_swallow_errors_or_retry(self):
        calls = []

        def fails(value: int) -> int:
            calls.append(value)
            raise ValueError("synthetic failure")

        with self.assertRaisesRegex(ValueError, "synthetic failure"):
            invoke_once(fails, value=2)
        self.assertEqual(calls, [2])

    def test_import_has_no_computation(self):
        # Guard the actual demo callables before importing the workflow/entry.
        program = """
import scientificflow.graph_runtime as runtime
def unexpected(**kwargs):
    raise AssertionError("implicit analysis call on import")
runtime.invoke_once = unexpected
import scientificflow.demo
import scientificflow.__main__
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", program], cwd=ROOT,
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "")

    def test_module_entry_point(self):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "scientificflow"], cwd=ROOT,
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout), {"add": 5, "multiply": 20})
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
