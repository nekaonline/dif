import os
import tempfile
from pathlib import Path

# مسیر داده‌های تست باید پیش از import ماژول‌های برنامه تنظیم شود.
TEST_DATA_DIR = Path(tempfile.mkdtemp(prefix="dif-test-data-"))
os.environ["DIF_DATA_DIR"] = str(TEST_DATA_DIR)
os.environ["DIF_SEED_DEMO"] = "0"

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return TEST_DATA_DIR
