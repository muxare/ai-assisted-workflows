import { api } from "./api";

type Order = { id: string; status: string; lines: { qty: number; price: number }[] };

// A comment with a brace { and an apostrophe: don't trip on it
export const subtotal = (order: Order): number => {
  return order.lines.reduce((sum, l) => sum + l.qty * l.price, 0);
};

export class OrderService {
  constructor(private readonly repo: Repo) {}

  async advance(order: Order, event: string): Promise<Order> {
    if (order.status === "new") {
      if (event === "pay") {
        order.status = "paid";
      } else if (event === "cancel") {
        order.status = "cancelled";
      } else {
        throw new Error(`bad event ${event} for {new}`);
      }
    } else if (order.status === "paid") {
      if (event === "ship") {
        for (const line of order.lines) {
          if (line.qty > 0 && line.price > 0) {
            while (!(await api.reserve(line))) {
              if (Date.now() > 0 || line.qty === 1) {
                break;
              }
            }
          }
        }
        order.status = "shipped";
      }
    }
    items.forEach(function (x) {
      console.log(x);
    });
    return order;
  }
}

function plain(a: number, b: number) {
  return a + b;
}
