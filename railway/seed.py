# Railway wrapper, worker: on the first start for a work pool, create the pool (process type) and
# an example deployment the owner can run from the UI. An existing pool is left as it is, so a
# deleted example stays deleted and changes to the pool are kept.
import asyncio
import os
import subprocess
import sys

from prefect.client.orchestration import get_client
from prefect.exceptions import ObjectNotFound

POOL = os.environ["PREFECT_WORK_POOL"]


async def pool_exists() -> bool:
    async with get_client() as client:
        try:
            await client.read_work_pool(POOL)
            return True
        except ObjectNotFound:
            return False


def main() -> int:
    if asyncio.run(pool_exists()):
        print(f"[railway] work pool '{POOL}' exists; nothing to set up")
        return 0
    subprocess.run(["prefect", "--no-prompt", "work-pool", "create", POOL, "--type", "process"],
                   check=True)
    from prefect import flow

    hello = flow.from_source(source="/opt/railway/flows", entrypoint="hello.py:hello")
    hello.deploy(name="example", work_pool_name=POOL, description=(
        "Example from the Railway template: Run > Quick run, then watch the logs. Delete it any time."),
        print_next_steps=False, ignore_warnings=True)
    print(f"[railway] created work pool '{POOL}' and the example deployment hello/example")
    return 0


if __name__ == "__main__":
    sys.exit(main())
