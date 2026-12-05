import unittest

from app.main import app


class RouteTableTests(unittest.TestCase):
    """Pins the public API paths the frontend depends on."""

    def setUp(self):
        paths = app.openapi()["paths"]
        self.routes = {(method.upper(), path) for path, ops in paths.items() for method in ops}

    def test_expected_routes_exist(self):
        expected = {
            ("GET", "/api/v1/health"),
            ("GET", "/api/v1/ready"),
            ("POST", "/api/v1/auth/register"),
            ("POST", "/api/v1/auth/login"),
            ("GET", "/api/v1/documents/"),
            ("POST", "/api/v1/documents/upload"),
            ("DELETE", "/api/v1/documents/{document_id}"),
            ("POST", "/api/v1/query"),
            ("GET", "/api/v1/search"),
        }
        self.assertLessEqual(expected, self.routes, expected - self.routes)

    def test_old_nested_paths_are_gone(self):
        old = {
            ("POST", "/api/v1/documents/auth/login"),
            ("POST", "/api/v1/documents/auth/register"),
            ("POST", "/api/v1/documents/query"),
            ("GET", "/api/v1/documents/search"),
        }
        self.assertFalse(old & self.routes)


if __name__ == "__main__":
    unittest.main()
