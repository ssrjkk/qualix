"""QUALIX — QA automation platform by ssrjkk."""

# Единственный источник номера версии: его показывают OpenAPI, /health/ready и
# тесты. pyproject.toml обязан совпадать — это проверяет
# tests/unit/test_app_factory.py::TestAppMetadata::test_version_matches_pyproject.
__version__ = "1.5.1"
