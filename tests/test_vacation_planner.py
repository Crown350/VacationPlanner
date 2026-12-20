from datetime import date
import hashlib
import os
import tempfile
import unittest
from unittest.mock import patch

import database


class VacationPlannerDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_vacation.db")
        self.patcher = patch.object(database, "DB_NAME", self.db_path)
        self.patcher.start()
        database.init_db()

    def tearDown(self):
        self.patcher.stop()
        self.tmpdir.cleanup()

    def test_seed_creates_demo_accounts(self):
        admin = database.authenticate_user("admin", "admin123")
        manager = database.authenticate_user("manager", "manager123")
        user = database.authenticate_user("user", "user123")
        self.assertIsNotNone(admin)
        self.assertEqual(admin["role"], "hr")
        self.assertIsNotNone(manager)
        self.assertEqual(manager["role"], "manager")
        self.assertIsNotNone(user)
        self.assertEqual(user["role"], "employee")
        self.assertIsNone(database.authenticate_user("admin", "wrong"))

    def test_password_hashing_and_legacy_verify(self):
        hashed = database.hash_password("s3cr3t!")
        self.assertTrue(hashed.startswith("pbkdf2_sha256$"))
        self.assertTrue(database.verify_password("s3cr3t!", hashed))
        self.assertFalse(database.verify_password("wrong", hashed))

        # Two hashes of the same password must use different salts.
        self.assertNotEqual(hashed, database.hash_password("s3cr3t!"))

        legacy = hashlib.sha256(f"oldpass{database.LEGACY_SALT}".encode("utf-8")).hexdigest()
        self.assertTrue(database.verify_password("oldpass", legacy))
        self.assertFalse(database.verify_password("other", legacy))

    def test_calculate_business_days(self):
        # Mon 2026-03-02 to Fri 2026-03-06 -> 5 business days
        self.assertEqual(database.calculate_business_days(date(2026, 3, 2), date(2026, 3, 6)), 5)
        # Sat-Sun -> 0
        self.assertEqual(database.calculate_business_days(date(2026, 3, 7), date(2026, 3, 8)), 0)
        # Fri to Mon -> 2
        self.assertEqual(database.calculate_business_days(date(2026, 3, 6), date(2026, 3, 9)), 2)
        # Reversed -> 0
        self.assertEqual(database.calculate_business_days(date(2026, 3, 10), date(2026, 3, 9)), 0)

    def test_create_and_validate_vacation_request(self):
        emp = database.authenticate_user("user", "user123")
        ok, _ = database.create_vacation_request(emp["id"], date(2026, 3, 10), date(2026, 3, 9))
        self.assertFalse(ok)

        ok, _ = database.create_vacation_request(emp["id"], date(2026, 3, 7), date(2026, 3, 8))
        self.assertFalse(ok)

        # Too long (> 28 business days)
        ok, _ = database.create_vacation_request(emp["id"], date(2026, 1, 1), date(2026, 3, 31))
        self.assertFalse(ok)

        ok, _ = database.create_vacation_request(emp["id"], date(2026, 3, 2), date(2026, 3, 6), "Отдых")
        self.assertTrue(ok)

        rows = database.get_user_vacations(emp["id"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["start_date"], "2026-03-02")
        self.assertEqual(rows[0]["end_date"], "2026-03-06")
        self.assertEqual(rows[0]["status"], "pending")

    def test_process_vacation_request_atomic_and_balance_checked(self):
        emp = database.authenticate_user("user", "user123")
        # Create two 15-business-day requests (total 30 > 28 balance)
        ok1, _ = database.create_vacation_request(emp["id"], date(2026, 3, 2), date(2026, 3, 20))
        ok2, _ = database.create_vacation_request(emp["id"], date(2026, 4, 6), date(2026, 4, 24))
        self.assertTrue(ok1)
        self.assertTrue(ok2)

        pending = database.get_pending_vacations_for_department(emp["department_id"])
        self.assertEqual(len(pending), 2)

        first_id, second_id = pending[0]["id"], pending[1]["id"]
        ok, _ = database.process_vacation_request(first_id, "approved")
        self.assertTrue(ok)
        self.assertEqual(database.get_user_by_id(emp["id"])["remaining_vacation_days"], 13)

        # Double-approval must be rejected and must not deduct twice.
        ok, _ = database.process_vacation_request(first_id, "approved")
        self.assertFalse(ok)
        self.assertEqual(database.get_user_by_id(emp["id"])["remaining_vacation_days"], 13)

        # Second request requires 15 days > 13 remaining -> must fail.
        ok, _ = database.process_vacation_request(second_id, "approved")
        self.assertFalse(ok)
        self.assertEqual(database.get_user_by_id(emp["id"])["remaining_vacation_days"], 13)

        # Rejecting leaves balance untouched.
        ok, _ = database.process_vacation_request(second_id, "rejected")
        self.assertTrue(ok)
        self.assertEqual(database.get_user_by_id(emp["id"])["remaining_vacation_days"], 13)

    def test_create_user_and_report_handles_null_department(self):
        self.assertTrue(database.create_user("nodept", "pass123", "employee", "Без Отдела", None, None))
        self.assertFalse(database.create_user("nodept", "other", "employee", "Дубликат", None, None))
        user = database.authenticate_user("nodept", "pass123")
        self.assertIsNotNone(user)

        ok, _ = database.create_vacation_request(user["id"], date(2026, 5, 4), date(2026, 5, 8))
        self.assertTrue(ok)
        report = database.get_vacations_for_report()
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]["dept"], "Без отдела")

        database.delete_user(user["id"])
        self.assertIsNone(database.get_user_by_id(user["id"]))

    def test_neutralize_formula(self):
        self.assertEqual(database.neutralize_formula("=SUM(A1:A2)"), "'=SUM(A1:A2)")
        self.assertEqual(database.neutralize_formula("+123"), "'+123")
        self.assertEqual(database.neutralize_formula("-1"), "'-1")
        self.assertEqual(database.neutralize_formula("@cmd"), "'@cmd")
        self.assertEqual(database.neutralize_formula("Обычный текст"), "Обычный текст")
        self.assertEqual(database.neutralize_formula(42), 42)


if __name__ == "__main__":
    unittest.main()
