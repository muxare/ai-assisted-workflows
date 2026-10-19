void Handle(Order order, OrderEvent e) {
    if (order.State == OrderState.New && e == OrderEvent.Pay) { order.State = OrderState.Paid; }
    else if (order.State == OrderState.Paid && e == OrderEvent.Ship) { order.State = OrderState.Shipped; }
    else if (order.State == OrderState.Shipped && e == OrderEvent.Deliver) { order.State = OrderState.Delivered; }
}
