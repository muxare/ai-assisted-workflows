import shop.domain.order
import requests
from shop import billing, domain
from shop.missing import thing
from nsdemo import util
from .billing.tax import rate


def main():
    return shop.domain.order.Order(), requests, billing, domain, thing, util, rate
