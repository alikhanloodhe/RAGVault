import unittest

from app.models.models import UserDocument


class UserDocumentTimestampTests(unittest.TestCase):
    def test_uploaded_at_default_is_timezone_aware(self):
        # uploaded_at maps to TIMESTAMP WITH TIME ZONE; SQLModel rejects naive
        # datetimes there, which previously made every upload fail with a 500.
        doc = UserDocument(user_id=1, filename="a.pdf", content_type="application/pdf", size_bytes=1)
        self.assertIsNotNone(doc.uploaded_at.tzinfo)
        self.assertEqual(doc.uploaded_at.utcoffset().total_seconds(), 0)


if __name__ == "__main__":
    unittest.main()
