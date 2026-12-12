import os
import unittest
from unittest.mock import patch

from src.web_app import Handler


class _Request:
    def __init__(self, key=""):
        self.headers = {"X-API-Key": key}


class WebSecurityTests(unittest.TestCase):
    def test_api_fails_closed_without_key(self):
        handler = object.__new__(Handler)
        handler.headers = {}
        with patch.dict(os.environ, {"APP_API_KEY": "", "ALLOW_UNAUTHENTICATED_API": ""}, clear=False):
            self.assertFalse(handler._authorized())

    def test_api_uses_constant_time_key_check(self):
        handler = object.__new__(Handler)
        handler.headers = {"X-API-Key": "strong-key"}
        with patch.dict(os.environ, {"APP_API_KEY": "strong-key"}, clear=False):
            self.assertTrue(handler._authorized())
        handler.headers = {"X-API-Key": "wrong-key"}
        with patch.dict(os.environ, {"APP_API_KEY": "strong-key"}, clear=False):
            self.assertFalse(handler._authorized())


