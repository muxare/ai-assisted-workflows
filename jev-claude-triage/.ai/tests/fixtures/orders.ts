interface Db { carts: any; stock: any; orders: any }
interface Order { status: string; id: string }

export async function placeOrder(req: any, db: Db): Promise<{ status: number; error?: string }> {
  if (!req.cartId) {
    throw new Error("missing cart");
  }
  if (!req.customerId) {
    throw new Error("missing customer");
  }
  const cart = await db.carts.find(req.cartId);
  if (cart === null) {
    return { status: 404 };
  }
  let total: number;
  try {
    total = price(cart);
  } catch (e) {
    return { status: 400, error: "pricing failed" };
  }
  const reserved = await db.stock.reserve(cart.items);
  if (!reserved) {
    return { status: 409 };
  }
  await db.orders.save({ cartId: req.cartId, total });
  return { status: 201 };
}

export function describe(order: Order): string {
  switch (order.status) {
    case "new":
      return "Waiting for payment";
    case "paid":
      return "Being packed";
    case "shipped":
      return "On its way";
    case "cancelled":
      return "Cancelled";
    default:
      return "Unknown";
  }
}

export function canCancel(order: Order): boolean {
  return order.status === "new" || order.status === "paid";
}

export function syncAll(ids: string[]): void {
  ids.forEach((id) => fetch(`/sync/${id}`));
  setTimeout(() => fetch("/done"), 100);
}

export const add = (a: number, b: number): number => a + b;

function price(cart: any): number {
  return cart.items.length * 10;
}
