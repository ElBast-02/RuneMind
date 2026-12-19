"""Exercise recommendation inspection in a dedicated fictional Task 4 browser database."""

import os

import test_task3a_browser
from backend.task3b_import import populate


class Task4BrowserTests(test_task3a_browser.Task3ABrowserTests):
    task = "4"
    database_url = os.environ.get("RUNEMIND_TASK4_BROWSER_DATABASE_URL")
    populate = staticmethod(lambda engine, target, path, digest: populate(engine, target, path, digest, task="4"))
