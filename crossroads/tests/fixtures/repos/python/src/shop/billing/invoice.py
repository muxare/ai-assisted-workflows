import os.path
from typing import Protocol

from ..domain.order import Order
from . import tax


class Priced(Protocol):
    def price(self) -> int: ...


def total(order: Order) -> int:
    return tax.rate() + len(os.path.sep)
