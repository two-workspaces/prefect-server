# Deploy and Host Prefect on Railway

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/prefect-workflows?referralCode=sLjDXb&utm_medium=integration&utm_source=button&utm_campaign=prefect-workflows)

[Prefect](https://github.com/PrefectHQ/prefect) is a workflow orchestration framework for Python: turn functions into flows and tasks with a decorator, then schedule them, retry what fails, and watch every run and its logs in a web UI. This template runs the official Prefect 3.9.8 image as a server (API, UI and scheduler) behind a password, with its own Postgres and a worker that runs your deployed flows, plus an example deployment you can run in one click.

## About Hosting Prefect

**Sign in.** Wait for the first deploy, open the Prefect service's domain and paste the whole value of `PREFECT_SERVER_API_AUTH_STRING` (`admin:` followed by a generated password) from the service's **Variables** tab into the login box. Every page of the UI and every API call needs it. To change it, set a new value in Railway: the worker picks it up too.

**Run the example.** Under **Deployments** open `hello/example`, then **Run > Quick run**. The worker starts it within a few seconds; the run's page shows each task and its logs. Delete the example whenever you like.

**Deploy your own flows.** On your computer, `pip install prefect`, then point the CLI at your server:

```
export PREFECT_API_URL=https://your-domain/api
export PREFECT_API_AUTH_STRING='admin:your-password'
```

The worker fetches your code from Git at every run, so deploy from a repository:

```python
from prefect import flow

flow.from_source(
    "https://github.com/you/your-repo.git",
    entrypoint="flows/etl.py:etl",
).deploy(name="etl", work_pool_name="railway", cron="0 * * * *")
```

`prefect deploy` with a `prefect.yaml` works the same way. For a private repository, add a GitHub credentials block or a token in the URL. Packages your flows import go in the worker's `EXTRA_PIP_PACKAGES` (space-separated), installed at each start.

**Without the worker.** A flow you run on your own machine with the two variables set reports to this server as well, so you can use Prefect only for its UI, logs and history and remove the worker service.

## Common Use Cases

- Scheduled ETL and data pipelines in plain Python
- Retries, caching and alerts around scripts that call flaky APIs
- Machine learning jobs: training, batch scoring, reports
- One place to see every run, its logs and what failed

## Dependencies for Prefect Hosting

- Postgres (included, private)

### Deployment Dependencies

- [Prefect on GitHub](https://github.com/PrefectHQ/prefect)
- [Prefect documentation](https://docs.prefect.io/v3/get-started)
- [Template source on GitHub](https://github.com/two-workspaces/prefect-server)

### Implementation Details

- **Three services.** Prefect (API, UI and the scheduler and other background services in one process), Prefect Worker (a process worker for the `railway` work pool) and Postgres. The worker talks to the server over Railway's private network and has no public address.
- **Your data:** flows, deployments, runs, logs, blocks and variables are in Postgres on its volume, so redeploys and upgrades keep them. Results of tasks and the worker's clones of your code are not kept: each run starts fresh.
- **The password is the only lock.** Prefect's open-source server has a single shared login and no user accounts or roles; anyone with it can run code on the worker. Keep it long and random. Strangers get 401 from the API and see only the login box.
- **Flows run inside the worker container,** each as its own Python process. How many run at once follows the worker's memory: 1 at 0.5 GB, 3 at 1 GB, up to 10; set `WORKER_CONCURRENCY_LIMIT` to choose. A flow that loads a lot of data needs a worker with more memory. For more capacity add a second worker service with the same variables.
- **A clear page instead of a crash loop:** if a variable is malformed, the password is weak, Postgres can't be reached or the service has too little memory, the domain shows a page that says what to fix.
- **Custom domain:** add it to the Prefect service; the UI works on any address. Change the worker's `PREFECT_UI_URL` to match so links in its logs point there.
- **Email and Slack alerts:** Automations send through blocks (Slack webhook, Microsoft Teams, SendGrid and others) over HTTPS, which works on every plan. Railway opens outbound SMTP on the Pro plan and above only.
- **Memory:** the server uses about 0.35 GB, also under steady API traffic; the worker about 0.2 GB with one run going and about 0.4 GB with three; Postgres about 0.1 GB. Each service fits in 0.5 GB, so the template runs on every plan. Below 0.4 GB the server shows a page asking for more memory instead of starting.
- **No analytics:** the template turns off Prefect's anonymous usage reporting and the UI's Prefect Cloud promotions.
- **Upgrades:** the template pins a Prefect release. New releases are tested and pushed to the template's repository, and Railway offers them to your deploys as an update; the server migrates the database on its next boot. Keep the Prefect version on your computer the same as the server's.

## Why Deploy Prefect on Railway?

Railway is a singular platform to deploy your infrastructure stack. Railway will host your infrastructure so you don't have to deal with configuration, while allowing you to vertically and horizontally scale it.

By deploying Prefect on Railway, you are one step closer to supporting a complete full-stack application with minimal burden. Host your servers, databases, AI agents, and more on Railway.

---

This is an independent community template, not affiliated with or endorsed by Prefect Technologies, Inc. Prefect is Apache-2.0 licensed; "Prefect" is a trademark of its owner. The template's own files, icon included, are MIT licensed.
