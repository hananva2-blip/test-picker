import json
import shutil
import sys

import pytest

import main
from picker import LearnError, learn, pick

DISCOUNTS, CART = "shop/discounts.py", "shop/cart.py"


@pytest.fixture(scope="module")
def learned():
    return learn(main.DEMO)


@pytest.fixture
def shop(tmp_path):
    return shutil.copytree(main.DEMO, tmp_path / "shop")


def change(shop, file, old, new):
    text = (shop / file).read_text()
    assert old in text
    (shop / file).write_text(text.replace(old, new, 1))


def names(shop, learned):
    return {test.split("::")[-1].split("[")[0] for test in pick(shop, learned)[0]}


def test_nothing_changed(shop, learned):
    assert pick(shop, learned) == ({}, [])


def test_only_tests_that_run_the_function(shop, learned):
    change(shop, "shop/shipping.py", "1 if express else 5", "2 if express else 5")
    assert names(shop, learned) == {"test_days"}


def test_method(shop, learned):
    change(shop, CART, "del self.items[name]", "self.items.pop(name, None)")
    assert names(shop, learned) == {"test_remove"}


def test_comments_and_empty_lines_change_nothing(shop, learned):
    change(shop, DISCOUNTS, "def discount", "# a comment\n\n\ndef discount")
    assert names(shop, learned) == set()


@pytest.mark.parametrize(
    ("file", "old", "new"),
    [
        (DISCOUNTS, "MAX_PERCENT = 50", "MAX_PERCENT = 60"),
        ("pytest.ini", "testpaths = tests", "testpaths = tests\naddopts = -q"),
        ("shop/prices.json", "500", "501"),
        (DISCOUNTS, "def discount", "def discount("),  # does not compile
        (
            "tests/conftest.py",
            "@pytest.fixture\n",
            "@pytest.fixture\ndef x(): ...\n@pytest.fixture\n",
        ),
    ],
)
def test_everything_runs_when_the_effect_is_not_known(shop, learned, file, old, new):
    change(shop, file, old, new)
    assert len(pick(shop, learned)[0]) == 16


def test_function_of_a_shared_fixture_belongs_to_all_its_tests(shop, learned):
    """load_prices() ran only once, before the first test that needed it."""
    change(shop, "shop/catalog.py", "return json.loads", "return dict() or json.loads")
    assert names(shop, learned) == {
        "test_add", "test_add_nothing", "test_remove", "test_total",
        "test_search", "test_search_without_results", "test_prices_are_positive",
    }  # fmt: skip


def test_new_changed_and_deleted_tests(shop, learned):
    change(shop, "tests/test_shipping.py", "def test_express", "def test_express_changed")
    (shop / "tests" / "test_new.py").write_text("class TestNew:\n    def test_a(self): ...\n")
    picked, _ = pick(shop, learned)
    assert set(picked) == {
        "tests/test_new.py::TestNew::test_a",
        "tests/test_shipping.py::test_express_changed",
    }


def test_new_cases_of_a_test_run_too(shop, learned):
    change(shop, "tests/test_cart.py", "(1, 5)", "(1, 5), (2, 10)")
    assert list(pick(shop, learned)[0]) == ["tests/test_cart.py::test_total"]
    change(shop, "tests/test_cart.py", "import pytest", "import pytest\n\nCASES = [1]")
    assert list(pick(shop, learned)[0]) == ["tests/test_cart.py"]


def test_deleted_test_file(shop, learned):
    (shop / "tests" / "test_cart.py").unlink()
    assert names(shop, learned) == set()


def test_new_function_and_import_do_not_run_everything(shop, learned):
    change(shop, DISCOUNTS, "MAX_PERCENT", "import math\n\ndef new(): ...\n\nMAX_PERCENT")
    assert names(shop, learned) == set()


def test_import_from_another_place_runs_everything(shop, learned):
    change(shop, CART, "import bulk_percent, discount", "import discount, discount as bulk_percent")
    assert len(pick(shop, learned)[0]) == 16


def test_tests_that_cannot_be_seen_always_run(tmp_path):
    (tmp_path / "code.py").write_text("def a(): return 1\n")
    (tmp_path / "test_x.py").write_text(
        "import subprocess, pytest\n"
        "def test_program(): subprocess.run(['true'])\n"
        "def test_fails(): assert 0\n"
        "@pytest.mark.skip\ndef test_skipped(): ...\n"
        "def test_simple(): ...\n"
    )
    learned = learn(tmp_path)
    assert names(tmp_path, learned) == set()
    (tmp_path / "code.py").write_text("def a(): return 2\n")
    assert names(tmp_path, learned) == {"test_program", "test_fails", "test_skipped"}


def test_pytest_that_cannot_run(tmp_path):
    (tmp_path / "test_x.py").write_text("import nothing_like_this\n")
    with pytest.raises(LearnError, match="nothing_like_this"):
        learn(tmp_path)


def test_command_line(shop, tmp_path, monkeypatch, capsys):
    def run(*options):
        monkeypatch.setattr(sys, "argv", ["main.py", *map(str, options)])
        return main.main()

    assert run("pick", shop) == 2  # not learned yet
    assert run("learn", shop) == 0
    assert run("pick", shop, "--run") == 0
    change(shop, DISCOUNTS, "/ 100", "/ 10")
    out = tmp_path / "picks.json"
    assert run("pick", shop, "--run", "--json", out) == 1  # the bug was found
    assert len(json.loads(out.read_text())["tests"]) == 5
    assert "Run 5 tests. All the tests: 16" in capsys.readouterr().out
