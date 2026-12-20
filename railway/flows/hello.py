"""The example deployment the Railway template creates on the worker's first start.

Run it from the Prefect UI: Deployments > hello/example > Run > Quick run. The worker picks it up
within a few seconds and the run's logs show each task. Delete it whenever you like; it is not
created again unless the work pool itself is new.
"""
import platform
import time

from prefect import flow, task


@task(retries=1)
def greet(name: str) -> str:
    message = f"Hello, {name}!"
    print(message)
    return message


@task
def count(to: int) -> int:
    total = 0
    for i in range(1, to + 1):
        total += i
        time.sleep(0.2)
    print(f"1 + 2 + ... + {to} = {total}")
    return total


@flow(log_prints=True)
def hello(name: str = "Railway", to: int = 10) -> dict:
    """Says hello, adds up a few numbers and reports where it ran."""
    message = greet(name)
    total = count(to)
    print(f"Ran on {platform.node()} with Python {platform.python_version()}")
    return {"message": message, "total": total}


if __name__ == "__main__":
    hello()
