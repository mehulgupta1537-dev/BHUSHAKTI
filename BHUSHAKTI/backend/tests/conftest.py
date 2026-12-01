"""Runs before any test module is imported: isolate test data from the real artifacts folder
(previously the API test wrote 'Test observation' rows into the real SQLite DB) and force offline mode."""
import os, tempfile
os.environ["BHUSHAKTI_ARTIFACTS"] = tempfile.mkdtemp(prefix="bhushakti-test-")
os.environ["LIVE_DATA_ENABLED"] = "false"
