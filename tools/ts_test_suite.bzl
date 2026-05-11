"""Macro that creates a ts_project + one js_test per test file."""

load("@aspect_rules_js//js:defs.bzl", "js_test")
load("@aspect_rules_swc//swc:defs.bzl", "swc")
load("@aspect_rules_ts//ts:defs.bzl", "ts_project")

def ts_test_suite(deps = [], tsconfig = None, node_options = []):
    """Compiles test/**/*.test.ts and creates a js_test for each file.

    Args:
        deps: Dependencies for the test compilation.
        tsconfig: tsconfig to use. Defaults to the package's tsconfig.json.
        node_options: Extra node options passed to each js_test.
    """
    srcs = native.glob(["test/**/*.test.ts"])
    if not srcs:
        return

    ts_project(
        name = "test_lib",
        srcs = srcs,
        transpiler = swc,
        tsconfig = tsconfig or "tsconfig.json",
        declaration = True,
        declaration_map = True,
        source_map = True,
        incremental = True,
        deps = deps,
    )

    for src in srcs:
        # test/example.test.ts -> example_test
        name = src.removeprefix("test/").removesuffix(".test.ts").replace("/", "_") + "_test"
        js_test(
            name = name,
            entry_point = src.removesuffix(".ts") + ".js",
            data = [":test_lib"],
            node_options = ["--test"] + node_options,
        )
