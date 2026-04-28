"""Bazel pytest runner. Invokes pytest on the test files passed as arguments."""

import sys

import pytest

sys.exit(pytest.main(["-xvs"] + sys.argv[1:]))
