def ship(order):
    if order.status == "paid":
        order.status = "shipped"
    elif order.status == "new":
        raise ValueError("not paid")
    elif order.status == "shipped":
        raise ValueError("already shipped")
