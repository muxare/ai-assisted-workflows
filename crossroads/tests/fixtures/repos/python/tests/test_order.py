import unittest

from shop.domain.order import Order


class OrderTests(unittest.TestCase):
    def test_order(self):
        self.assertTrue(Order())
