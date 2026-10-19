def ship(order):
    if order.flag == "paid":
        order.flag = "shipped"
    elif order.flag == "new":
        raise ValueError("not paid")
    elif order.flag == "shipped":
        raise ValueError("already shipped")
