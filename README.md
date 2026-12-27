# Test picker

Runs only the tests that a code change can affect. It learns which functions every test runs, and after a change it picks the tests that need to run and says why. No AI, and nothing to install in your project.

```
$ python main.py pick ../shop
changed: discount() in shop/discounts.py changed
  tests/test_cart.py::test_total[1-5]
    discount() in shop/discounts.py changed
  ...
Run 5 tests. All the tests: 16
```

## Run it

```bash
python main.py learn ../my-project         # runs all the tests once
python main.py pick ../my-project          # after a change: what should run, and why
python main.py pick ../my-project --run    # and run it
python main.py demo                        # a small shop with one change
```

It needs Python 3.12 or newer in the project, and uses the project's own `.venv` if there is one. In CI, learn on the main branch and pick on pull requests. Still run all the tests before a release.

## Does it skip a test that would fail?

`python evaluate.py` breaks a project in many small ways: `+` becomes `-`, `<` becomes `>=`, a number changes, a function returns nothing. After each change it runs all the tests, and checks that every test that failed was also picked.

| Project | Changes | Break a test | A failing test was skipped | Tests that run, on average |
|---|---|---|---|---|
| The demo shop | 35 | 35 | 0 | 30% |
| [api-test-generator](https://github.com/hananva2-blip/api-test-generator) | 30 | 22 | 0 | 35% |

The first one runs on every push.

## How it decides

| What changed | What runs |
|---|---|
| A function | The tests that ran it, also through a shared fixture |
| A test | That test |
| Code outside functions, settings, or a data file that the tests read | Everything |
| A comment, an empty line or a document | Nothing |
| A test that uses a server or another program | It runs after every change, because its code can't be seen |
| A test that failed or was skipped last time | It runs after every change |

When it is not sure, it runs more tests and not fewer.

## Limits

- A result that is kept in memory between tests, for example with `lru_cache`, belongs only to the first test that needed it. Tests that use it later can be missed.
- Browser tests always run, because the site is outside the test's process.

## Files

`plugin.py` records what every test runs, with Python's `sys.monitoring`. `snapshot.py` splits the code to functions, and `picker.py` compares and picks.
