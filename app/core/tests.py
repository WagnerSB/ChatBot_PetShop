from django.test import SimpleTestCase


class HelloWorldViewTests(SimpleTestCase):
    def test_returns_hello_world(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'Hello, World!')
