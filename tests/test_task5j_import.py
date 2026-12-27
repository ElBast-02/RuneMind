"""Import the 23 made-up demo records twice and undo a failed import, in a database of their own."""

import os

import test_task5_import


class Task5JTransactionTests(test_task5_import.Task5TransactionTests):
    task = "5j"
    database_url = os.environ.get("RUNEMIND_TASK5J_IMPORT_DATABASE_URL")
    records = 23
