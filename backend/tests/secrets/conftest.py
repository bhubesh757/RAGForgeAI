"""Share the mocked-Gemini fixture across the secrets tests."""

from tests.secrets.test_wiring import gemini_mock

__all__ = ["gemini_mock"]
