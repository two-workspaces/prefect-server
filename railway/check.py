# Railway wrapper: checks run by entrypoint.sh before Prefect starts. Exit 0 = fine; otherwise
# the first line printed is the notice title and the rest its paragraphs.
#   check.py server-vars   variables of the Prefect service; prints the asyncpg database URL
#   check.py worker-vars   variables of the worker service
#   check.py db URL        signs in to Postgres          (11 = no answer yet, 10 = refused)
#   check.py api           worker: the server answers and accepts the password (same codes)
import asyncio
import base64
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

WEAK = {"admin", "password", "prefect", "changeme", "secret", "12345678", "123456789012"}


def fail(title, body, code=2):
    print(title)
    print(body)
    sys.exit(code)


def credentials(name, where):
    """The login is upstream's basic-auth string `user:password`, typed as one value in the UI."""
    value = os.environ.get(name, "")
    user, sep, password = value.partition(":")
    if not sep or not re.fullmatch(r"[A-Za-z0-9._@-]{1,64}", user):
        fail("Prefect's login is not set or not valid",
             f"{name} must be a username, a colon and a password, such as `admin:` followed by a "
             "long random password. The username takes letters, digits and . _ @ - only. Nothing "
             "has been started." + where)
    if len(password) < 12 or password.lower() in WEAK:
        fail("Prefect's password is too weak",
             f"The password in {name} (after the colon) is shorter than 12 characters or a "
             "well-known password. It is the only thing between a stranger and your flows, so "
             "nothing has been started.\n\nThe template generates `admin:${{secret(24)}}`. Set a "
             "long random password and redeploy." + where)


def server_vars():
    credentials("PREFECT_SERVER_API_AUTH_STRING", "")
    raw = os.environ.get("DATABASE_URL", "")
    u = urllib.parse.urlsplit(raw)
    if u.scheme not in ("postgres", "postgresql", "postgresql+asyncpg") or not u.hostname \
            or not u.username or not u.path.strip("/"):
        fail("Prefect's database address is not valid",
             f"DATABASE_URL must look like `postgresql://user:password@host:5432/database`. "
             "With the bundled database it is `${{Postgres.DATABASE_URL}}`.")
    try:
        u.port
    except ValueError:
        fail("Prefect's database address is not valid", "The port in DATABASE_URL is not a number.")
    # asyncpg takes no libpq options such as sslmode in the URL; the private network needs none.
    print(urllib.parse.urlunsplit(("postgresql+asyncpg", u.netloc, u.path, "", "")))


def worker_vars():
    credentials("PREFECT_API_AUTH_STRING", "\n\nOn the worker it is the server's: "
                "`${{Prefect.PREFECT_SERVER_API_AUTH_STRING}}`.")
    api = os.environ.get("PREFECT_API_URL", "")
    if not re.fullmatch(r"https?://[^/\s]+(/\S*)?/api", api):
        fail("The worker's server address is not valid",
             f"PREFECT_API_URL is `{api}`. It must end in /api; the template's value is "
             "`http://${{Prefect.RAILWAY_PRIVATE_DOMAIN}}:${{Prefect.PORT}}/api`.")
    pool = os.environ.get("PREFECT_WORK_POOL", "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}", pool):
        fail("The work pool's name is not valid",
             f"PREFECT_WORK_POOL is `{pool}`. Use letters, digits and . _ - only, such as `railway`.")


async def db(url):
    import asyncpg
    url = url.replace("postgresql+asyncpg://", "postgresql://", 1)
    try:
        conn = await asyncio.wait_for(asyncpg.connect(url, timeout=8), 12)
    except (asyncpg.InvalidPasswordError, asyncpg.InvalidAuthorizationSpecificationError) as e:
        fail("Prefect can't sign in to its database",
             f"Postgres refused the user or password: {e}.\n\nDATABASE_URL should be "
             "`${{Postgres.DATABASE_URL}}`. Postgres keeps the password it was first started with, "
             "so a changed POSTGRES_PASSWORD on the Postgres service doesn't change the database.", 10)
    except asyncpg.InvalidCatalogNameError as e:
        fail("Prefect's database doesn't exist", f"{e}. Check the database name in DATABASE_URL.", 10)
    except Exception as e:  # DNS not ready, Postgres starting, refused connection, timeout
        fail("Prefect can't reach its database",
             f"No answer from Postgres yet ({type(e).__name__}: {str(e)[:200]}). This is normal for "
             "the first minute of a deploy. If it lasts, check that the Postgres service is running "
             "and that DATABASE_URL is `${{Postgres.DATABASE_URL}}`.", 11)
    await conn.close()


def api():
    base = os.environ["PREFECT_API_URL"].rstrip("/")
    token = base64.b64encode(os.environ["PREFECT_API_AUTH_STRING"].encode()).decode()
    req = urllib.request.Request(f"{base}/admin/version", headers={"Authorization": f"Basic {token}"})
    try:
        body = urllib.request.urlopen(req, timeout=10).read()
    except urllib.error.HTTPError as e:
        if e.code == 401:
            fail("The Prefect server refused the worker's password",
                 "PREFECT_API_AUTH_STRING on the worker must be the server's login: "
                 "`${{Prefect.PREFECT_SERVER_API_AUTH_STRING}}`.", 10)
        fail("The Prefect server isn't ready", f"{base} answered HTTP {e.code}.", 11)
    except Exception as e:
        fail("The worker can't reach the Prefect server",
             f"No answer from {base} yet ({type(e).__name__}: {str(e)[:200]}). This is normal while "
             "the server starts. If it lasts, check that the Prefect service is running and that "
             "PREFECT_API_URL is `http://${{Prefect.RAILWAY_PRIVATE_DOMAIN}}:${{Prefect.PORT}}/api`.", 11)
    if not body.startswith(b'"'):  # the server's notice page also answers 200, with an object
        fail("The Prefect server isn't running",
             f"{base} shows the server's notice page; its domain says what to fix.", 11)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "server-vars":
        server_vars()
    elif cmd == "worker-vars":
        worker_vars()
    elif cmd == "db":
        asyncio.run(db(sys.argv[2]))
    elif cmd == "api":
        api()
