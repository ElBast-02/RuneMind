"""Run the shared complete browser journey against the Task 3B fixture."""

import os

import test_task3a_browser
from backend.task3b_import import populate


class Task3BBrowserTests(test_task3a_browser.Task3ABrowserTests):
    task = "3b"
    database_url = os.environ.get("RUNEMIND_TASK3B_BROWSER_DATABASE_URL")
    populate = staticmethod(populate)
