"""scripts/reset_demo.py must never touch a test database or a strangely named one (it drops the database)."""

import pytest

from scripts.reset_demo import reset_database


@pytest.mark.parametrize("name", ["is_backend_test", "x_test", "bad-name", "a b"])
def test_refuses_test_and_odd_database_names(name, tmp_path):
    with pytest.raises(SystemExit):
        reset_database(f"mysql+pymysql://u:p@127.0.0.1:3306/{name}", tmp_path)
    assert list(tmp_path.iterdir()) == []
