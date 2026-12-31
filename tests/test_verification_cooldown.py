import unittest
from datetime import datetime, timedelta

from migration.cogs.verification import VerificationModal, is_submission_cooldown_active
import inspect
import ast
import textwrap


class VerificationCooldownTests(unittest.TestCase):
    def test_modal_defers_before_database_or_api_work(self):
        source = inspect.getsource(VerificationModal.on_submit)
        tree = ast.parse(textwrap.dedent(source))
        method = tree.body[0]
        first_statement = method.body[0]
        self.assertIsInstance(first_statement, ast.Expr)
        self.assertIsInstance(first_statement.value, ast.Await)
        call = first_statement.value.value
        self.assertIsInstance(call, ast.Call)
        self.assertEqual(ast.unparse(call.func), "interaction.response.defer")

    def test_recent_pending_submission_is_limited(self):
        now = datetime(2026, 11, 11, 12, 0, 30)
        submitted = now - timedelta(seconds=30)
        self.assertTrue(is_submission_cooldown_active(submitted, now, 60))

    def test_old_submission_is_not_limited(self):
        now = datetime(2026, 11, 11, 12, 0, 0)
        submitted = now - timedelta(seconds=90)
        self.assertFalse(is_submission_cooldown_active(submitted, now, 60))

    def test_malformed_timestamp_fails_open(self):
        self.assertFalse(is_submission_cooldown_active("not-a-timestamp"))

    def test_zero_cooldown_disables_limit(self):
        self.assertFalse(is_submission_cooldown_active("2026-11-11 12:00:00", cooldown_seconds=0))


if __name__ == "__main__":
    unittest.main()
