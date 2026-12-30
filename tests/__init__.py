"""MedScribe tests. This file makes `tests` a real package: `from tests.conftest import ...` then finds the module already
loaded by pytest instead of loading it again (second encryption key, second database: defect seen in 18.5c)."""
