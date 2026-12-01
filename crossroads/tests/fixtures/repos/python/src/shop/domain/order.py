from abc import ABC, abstractmethod

from flask import jsonify

from shop.billing import invoice


class Repo(ABC):
    @abstractmethod
    def get(self, key): ...


class Order:
    def to_json(self):
        return jsonify(total=invoice.total(self))
