"""pytest_test — a py_test that actually runs pytest."""

load("@rules_python//python:defs.bzl", "py_test")

_RUNNER = "//tools:pytest_runner.py"

def pytest_test(name, srcs = None, deps = [], data = [], args = [], imports = [], **kwargs):
    """py_test wrapper that invokes pytest instead of running the file as a script.

    The runner is set as main, and the test files are passed as args to pytest.
    The `imports` from all deps are preserved because they're set on the
    py_test's deps, which rules_python resolves into sys.path entries.
    """
    if srcs == None:
        srcs = [name + ".py"]

    test_files = [native.package_name() + "/" + src for src in srcs
                  if src.endswith(".py") and not src.startswith("conftest") and not src.startswith("__init__")]

    py_test(
        name = name,
        srcs = [_RUNNER] + srcs,
        main = "pytest_runner.py",
        deps = deps,
        data = data,
        imports = imports,
        args = test_files + args,
        **kwargs
    )
