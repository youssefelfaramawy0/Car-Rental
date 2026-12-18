from django.apps import apps
from django.db import connections
from django.test.runner import DiscoverRunner


class ManagedTestRunner(DiscoverRunner):
    """
    Allows Django's test runner to create tables for unmanaged models
    (managed = False) and discover tests across project apps when
    `python manage.py test` is invoked without explicit labels.
    """

    def build_suite(self, test_labels=None, **kwargs):
        if not test_labels:
            test_labels = ["accounts", "rental"]
        return super().build_suite(test_labels=test_labels, **kwargs)

    def setup_databases(self, **kwargs):
        for model in apps.get_models():
            model._meta.managed = True

        # Temporarily disable FK checks on MySQL so admin migrations can run
        # before unmigrated custom user/domain tables are synced.
        for alias in connections:
            conn = connections[alias]
            if conn.vendor == "mysql":
                conn.settings_dict.setdefault("OPTIONS", {})
                old_init = conn.settings_dict["OPTIONS"].get("init_command", "")
                if "FOREIGN_KEY_CHECKS" not in old_init:
                    conn.settings_dict["OPTIONS"]["init_command"] = (
                        (old_init + "; " if old_init else "") + "SET FOREIGN_KEY_CHECKS=0"
                    )

        old_config = super().setup_databases(**kwargs)

        for alias in connections:
            conn = connections[alias]
            if conn.vendor == "mysql":
                with conn.cursor() as cur:
                    cur.execute("SET FOREIGN_KEY_CHECKS=1")

        return old_config
