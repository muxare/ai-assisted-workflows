import asyncio
from typing import Any


def daily_report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals = {}
    for row in rows:
        if row["kind"] == "meter":
            if row["value"] is not None:
                building = row["building"]
                if building not in totals:
                    totals[building] = 0
                totals[building] += row["value"]
    result = []
    for building, total in totals.items():
        if total > 0:
            result.append({"building": building, "kwh": total})
    return {"rows": result}


def update_device(device, event):
    if device.state == "provisioned" and event == "online":
        device.state = "online"
    elif device.state == "online" and event == "degrade":
        device.state = "degraded"
    elif device.state == "degraded" and event == "recover":
        device.state = "online"
    elif device.state == "online" and event == "offline":
        device.state = "offline"


async def poll(urls):
    for url in urls:
        asyncio.create_task(fetch(url))


async def fetch(url):
    await asyncio.sleep(0)


def add(a, b):
    return a + b
