# Deploy the buggy, patched or a custom version through the Defects4REST deploy modules.
import argparse, contextlib, importlib, io, os, re, shutil, subprocess, sys, threading, time
import requests

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Defects4REST lives inside trifix/ (fallback: the old ~/projects/Defects4REST); D4R_ROOT overrides.
D4R_ROOT = os.path.expanduser(os.environ.get("D4R_ROOT") or next(
    (p for p in (os.path.join(HERE, "Defects4REST"), "~/projects/Defects4REST")
     if os.path.isdir(os.path.expanduser(p))), os.path.join(HERE, "Defects4REST")))
TEMP_DIR = os.path.join(D4R_ROOT, "defects4rest", "data", "temp_project_data")

# Where each service runs once Defects4REST's deploy script has started it, and how to log in.
# Taken from the deploy scripts themselves (ports, compose files, admin credentials): this is
SERVICES = {
    "restcountries":   {"url": "http://localhost:8080/restcountries/rest"},
    "flowable-engine": {"url": "http://localhost:8080", "auth": "rest-admin:test",
                        "path_from_spec": True, "default_path": "/flowable-rest/service"},
    "kafka-rest":      {"url": "http://localhost:8082"},
    "awx":             {"url": "http://localhost:80", "auth": "admin:password"},
    # podman's script serves its API on :8082 (same as kafka-rest); deploy.py restarts it on :8083
    "podman":          {"url": "http://127.0.0.1:8083"},
    "seaweedfs":       {"url": "http://localhost:9333",
                        "services": {"MASTER_URL": "http://localhost:9333", "VOLUME_URL": "http://localhost:8080",
                                     "FILER_URL": "http://localhost:8888", "S3_URL": "http://localhost:8333",
                                     "WEBDAV_URL": "http://localhost:7333"}},
    # API key login: deploy.py installs Dolibarr and sets this key for the admin user (see _dolibarr_install)
    "dolibarr":        {"url": "http://localhost:8080", "path_from_spec": True, "default_path": "/api/index.php",
                        "auth": {"header": "DOLAPIKEY", "value": "trifix-dolibarr-api-key"}},
    # Jetty serves the WAR at /rest (spec servers: http://localhost:8080/rest). Login = two headers, X-User and
    # X-Token; the server starts with no users, so deploy.py registers this one (POST /users, see _envirocar_user)
    "envirocar-server": {"url": "http://localhost:8080/rest",
                         "auth": {"headers": {"X-User": "trifix", "X-Token": "trifix-envirocar-token"}}},
    # The next three get their token AFTER each deploy (see _dynamic_auth); "auth" is filled in then.
    # NetBox image: superuser admin/admin from the deploy script's env; token from /api/users/tokens/provision/
    "netbox":          {"url": "http://localhost:8080", "dynamic_auth": True},
    # NocoDB: the deploy's issue hook signs up admin@admin.com / @Admin123 (for some issues only); we sign
    # up if needed and sign in for a JWT, sent as the xc-auth header
    "nocodb":          {"url": "http://localhost:8080", "dynamic_auth": True},
    # Mastodon (built from source, port 3000): the deploy creates an admin and runs an OAuth password grant,
    # printing "Token: <access token>"; sent as "Authorization: Bearer <token>"
    "mastodon":        {"url": "http://localhost:3000", "dynamic_auth": True},
}

NOCODB_LOGIN = {"email": "admin@admin.com", "password": "@Admin123"}  # what the benchmark's hooks create
DEFAULT_URLS = {p: s["url"] for p, s in SERVICES.items()}  # kept for older callers


def service_info(project, issue=None):
    # dict(url, auth, services) for a project (missing keys -> None / {})
    s = SERVICES.get(project.lower(), {})
    url = s.get("url")
    if url and s.get("path_from_spec"):
        from cases import spec_base_path
        path = (spec_base_path(project, issue) if issue is not None else None) or s.get("default_path", "")
        url = url.rstrip("/") + path
    return {"url": url, "auth": s.get("auth"), "services": dict(s.get("services", {}))}

if D4R_ROOT not in sys.path:
    sys.path.insert(0, D4R_ROOT)


def _module(project):
    return importlib.import_module(f"defects4rest.src.deployment_scripts.deploy_{project.lower()}")


def _proj_dir(mod):
    # The deploy module's git checkout: REPO_DIR when the module keeps it in a subfolder (kafka-rest: ...
    return getattr(mod, "REPO_DIR", None) or getattr(mod, "PROJECT_DIR", None) or getattr(mod, "CLONE_DIR")


def _kafka_reset(mod):
    # kafka-rest: take the whole stack (zookeeper, broker, schema registry, kafka-rest) down with its volumes, so ...
    if os.path.isfile(os.path.join(mod.DOCKER_ROOT, "docker-compose.yml")):
        subprocess.run(mod.find_compose_cmd() + ["down", "-v", "--remove-orphans"], cwd=mod.DOCKER_ROOT,
                       capture_output=True)
        print("→ [deploy.py] kafka-rest stack reset (topics and data removed)", flush=True)


def bug_info(project, issue):
    from defects4rest.src.utils.issue_metadata import get_bug_info
    info = get_bug_info(project.lower(), int(issue))
    if not info:
        raise SystemExit(f"no metadata for {project}#{issue}")
    return info


def fix_perms(path):
    # Make everything under `path` owned by us
    if not os.path.isdir(path):
        return
    uid, gid = os.getuid(), os.getgid()
    subprocess.run(
        ["docker", "run", "--rm", "-v", f"{os.path.abspath(path)}:/d", "alpine",
         "chown", "-R", f"{uid}:{gid}", "/d"],
        check=True, capture_output=True,
    )


# --- AWX: two gaps in the benchmark's deploy_awx.py when versions are deployed one after another ---
# 1. Its cleanup removes the Postgres data dir with rmtree(ignore_errors=True), but the dir belongs to
AWX_HOME = os.path.expanduser("~/.awx")


def _awx_reset_db():
    compose_dir = os.path.join(AWX_HOME, "awxcompose")
    if os.path.isfile(os.path.join(compose_dir, "docker-compose.yml")):
        subprocess.run(["docker", "compose", "down", "-v"], cwd=compose_dir, capture_output=True)
    if os.path.isdir(os.path.join(AWX_HOME, "pgdocker")):
        subprocess.run(["docker", "run", "--rm", "-v", f"{AWX_HOME}:/x", "alpine", "rm", "-rf", "/x/pgdocker"],
                       capture_output=True)
        print("→ [deploy.py] removed the previous AWX database", flush=True)


def _awx_init_when_up(user, password, stop):
    # Wait for awx_task; if its image doesn't migrate on start, do what 17.x's launch script does
    deadline = time.time() + 600
    while not stop.is_set() and time.time() < deadline:
        if subprocess.run(["docker", "exec", "awx_task", "true"], capture_output=True).returncode == 0:
            break
        time.sleep(5)
    else:
        return
    if subprocess.run(["docker", "exec", "awx_task", "grep", "-q", "awx-manage migrate",
                       "/usr/bin/launch_awx_task.sh"], capture_output=True).returncode == 0:
        return  # 17.x: the image does it itself
    print("→ [deploy.py] this AWX image doesn't migrate on start; running migrate, provision_instance, "
          "register_queue and creating the admin user", flush=True)
    script = ("for i in $(seq 1 40); do awx-manage migrate --noinput && break; sleep 5; done; "
              "awx-manage provision_instance --hostname=$(hostname); "
              "awx-manage register_queue --queuename=tower --instance_percent=100; "
              "echo \"from django.contrib.auth.models import User; "
              f"User.objects.filter(username='{user}').exists() or "
              f"User.objects.create_superuser('{user}', 'root@localhost', '{password}')\" | awx-manage shell")
    r = subprocess.run(["docker", "exec", "awx_task", "bash", "-c", script], capture_output=True, text=True)
    print(f"→ [deploy.py] AWX init finished (exit {r.returncode})", flush=True)


AWX_WAIT_S = 1800  # the script's own wait is 8 min; a fresh AWX >= 21 database takes longer to migrate


def _awx_wait(mod):
    # Replacement for deploy_awx.wait_for_awx with a longer limit: ready = /api/v2/ping/ answers 200 JSON
    def wait():
        print(f"→ [deploy.py] waiting for AWX (up to {AWX_WAIT_S // 60} min) …", flush=True)
        t0 = time.time()
        while time.time() - t0 < AWX_WAIT_S:
            try:
                r = requests.get(f"{mod.AWX_URL}/api/v2/ping/", timeout=5)
                if r.status_code == 200 and r.json().get("instances") is not None:
                    print(f"→ [deploy.py] AWX ready after {time.time() - t0:.0f}s", flush=True)
                    return True
            except (requests.RequestException, ValueError):
                pass
            time.sleep(10)
        return False
    return wait


# --- dolibarr: the benchmark's deploy builds the checked-out code and starts it, but never installs
# Dolibarr (its wait_for_installation() and configure_api_and_modules() are never called): the
DOLI_CONF = """<?php
$dolibarr_main_url_root='http://localhost:8080';
$dolibarr_main_document_root='/var/www/html';
$dolibarr_main_url_root_alt='/custom';
$dolibarr_main_document_root_alt='/var/www/html/custom';
$dolibarr_main_data_root='/var/www/documents';
$dolibarr_main_db_host='db';
$dolibarr_main_db_port='3306';
$dolibarr_main_db_name='dolibarr';
$dolibarr_main_db_prefix='llx_';
$dolibarr_main_db_user='dolibarr';
$dolibarr_main_db_pass='dolibarr';
$dolibarr_main_db_type='mysqli';
$dolibarr_main_db_character_set='utf8';
$dolibarr_main_db_collation='utf8_unicode_ci';
$dolibarr_main_authentication='dolibarr';
$dolibarr_main_prod='0';
$dolibarr_main_force_https='0';
$dolibarr_main_restrict_os_commands='mysqldump, mysql, pg_dump, pgrestore';
$dolibarr_nocsrfcheck='1';
$dolibarr_main_instance_unique_id='trifix';
"""


def _doli_exec(container, cmd, user="www-data", check=True, timeout=900):
    r = subprocess.run(["docker", "exec", "-u", user, container, "sh", "-c", cmd],
                       capture_output=True, text=True, timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"[dolibarr] `{cmd[:80]}` failed ({r.returncode}): {(r.stderr or r.stdout)[-800:]}")
    return r


def _dolibarr_install(mod):
    key = SERVICES["dolibarr"]["auth"]["value"]
    container = mod.get_container_name()
    print(f"→ [deploy.py] installing Dolibarr in {container} (the benchmark leaves it at the install wizard) …",
          flush=True)
    for _ in range(60):  # the database container needs a moment after `up`
        if _doli_exec(container, "mysql -h db -u dolibarr -pdolibarr -e 'SELECT 1' dolibarr",
                      user="root", check=False).returncode == 0:
            break
        time.sleep(3)
    # step2.php refuses to run unless conf.php is writable ("Configuration file ... is not writable");
    # it is made read-only after step5, as the wizard advises
    _doli_exec(container, f"cat > /var/www/html/conf/conf.php <<'EOF'\n{DOLI_CONF}EOF\nchmod 666 /var/www/html/conf/conf.php")
    _doli_exec(container, "cd /var/www/html/install && php step2.php set en_US > /tmp/step2.log 2>&1; tail -3 /tmp/step2.log")
    if _doli_exec(container, "mysql -h db -u dolibarr -pdolibarr -sNe 'SELECT COUNT(*) FROM llx_const' dolibarr",
                  user="root", check=False).returncode:
        log2 = _doli_exec(container, "tail -c 1500 /tmp/step2.log", check=False).stdout
        raise RuntimeError(f"[dolibarr] install step2 did not create the tables:\n{log2}")
    # Dolibarr 21.0.0-beta (e.g. #29424): run from the command line, step5 initialises the user module
    # before the User class is loaded ("Class 'User' not found" in insert_cronjobs); the web wizard
    _doli_exec(container, "printf '%s\\n' '<?php' \"spl_autoload_register(function (\\$c) { if (\\$c === 'User') "
                          "{ require_once '/var/www/html/user/class/user.class.php'; } });\" > /tmp/autoload_user.php")
    _doli_exec(container, "cd /var/www/html/install && php -d auto_prepend_file=/tmp/autoload_user.php "
                          "step5.php 0 0 en_US set admin admin admin "
                          "> /tmp/step5.log 2>&1; touch /var/www/documents/install.lock; "
                          "chmod 440 /var/www/html/conf/conf.php")
    if _doli_exec(container, "mysql -h db -u dolibarr -pdolibarr -sNe "
                             "\"SELECT COUNT(*) FROM llx_user WHERE login='admin'\" dolibarr",
                  user="root", check=False).stdout.strip() in ("", "0"):
        log5 = _doli_exec(container, "tail -c 1500 /tmp/step5.log", check=False).stdout
        raise RuntimeError(f"[dolibarr] install step5 did not create the admin user:\n{log5}")
    print("→ [deploy.py] Dolibarr installed (admin user created); enabling the API with the benchmark's "
          "configure_api_and_modules() …", flush=True)
    mod.configure_api_and_modules()
    _doli_exec(container, "mysql -h db -u dolibarr -pdolibarr dolibarr -e "
                          f"\"UPDATE llx_user SET api_key='{key}', statut=1 WHERE login='admin'\"", user="root")
    # configure_api_and_modules() runs as root and leaves root-owned module folders in documents/;
    # PHP (www-data) then can't write dolibarr.log and prefixes every API response with
    _doli_exec(container, "chown -R www-data:www-data /var/www/documents", user="root")
    print("→ [deploy.py] API key set for the admin user", flush=True)


class _LinuxSed:
    # Stands in for the subprocess module inside deploy_mastodon.py, whose `sed -i '' ...` calls are macOS syntax: ...
    def __getattr__(self, name):
        return getattr(subprocess, name)

    def run(self, cmd, *a, **kw):
        if isinstance(cmd, (list, tuple)) and list(cmd[:3]) == ["sed", "-i", ""]:
            cmd = ["sed", "-i", *cmd[3:]]
        return subprocess.run(_compose_v2(cmd), *a, **kw)


def _compose_v2(cmd):
    # `docker-compose ...` -> `docker compose ...`
    if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "docker-compose":
        return ["docker", "compose", *cmd[1:]]
    return cmd


# Debian 11 (bullseye) left support in 2026: deb.debian.org now answers 404 for its security packages,
# so old images that `apt-get install` fail to build. Point bullseye images at archive.debian.org; other
_BULLSEYE_FIX = ('if grep -qs bullseye /etc/os-release; then printf "deb http://archive.debian.org/debian bullseye main\\n'
                 'deb http://archive.debian.org/debian-security bullseye-security main\\n" > /etc/apt/sources.list; '
                 'rm -f /etc/apt/sources.list.d/debian.sources; fi; ')


def _debian_archive_fix(repo):
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "vendor")]
        for f in files:
            if f == "Dockerfile" or f.endswith(".Dockerfile"):
                path = os.path.join(root, f)
                text = open(path).read()
                if "apt-get update" in text and "archive.debian.org" not in text:
                    open(path, "w").write(text.replace("apt-get update", _BULLSEYE_FIX + "apt-get update"))
                    print(f"→ [deploy.py] {os.path.relpath(path, repo)}: bullseye apt sources -> archive.debian.org",
                          flush=True)


def _mastodon_encryption_keys(repo):
    # Mastodon >= 4.3 refuses to migrate without ActiveRecord encryption keys
    import base64, secrets
    path = os.path.join(repo, ".env.production")
    if not os.path.isfile(path):
        return
    text = open(path).read()
    names = ("ACTIVE_RECORD_ENCRYPTION_PRIMARY_KEY", "ACTIVE_RECORD_ENCRYPTION_DETERMINISTIC_KEY",
             "ACTIVE_RECORD_ENCRYPTION_KEY_DERIVATION_SALT")
    missing = [n for n in names if not re.search(rf"^{n}=\S+", text, re.M)]
    if missing:
        with open(path, "a") as f:
            f.write("\n# added by trifix deploy.py\n")
            for n in missing:
                f.write(f"{n}={base64.b64encode(secrets.token_bytes(32)).decode()}\n")
        print(f"→ [deploy.py] .env.production: added {', '.join(missing)}", flush=True)


_MASTODON_TOKEN_RB = """
u = User.find_by!(email: 'admin@localhost')
u.update_columns(approved: true) if u.respond_to?(:approved)
scopes = 'read write follow push admin:read admin:write'
app = Doorkeeper::Application.find_or_create_by!(name: 'trifix') { |a| a.redirect_uri = 'urn:ietf:wg:oauth:2.0:oob'; a.scopes = scopes }
t = Doorkeeper::AccessToken.create!(application_id: app.id, resource_owner_id: u.id, scopes: scopes)
puts "TRIFIX_TOKEN=#{t.token}"
"""


def _mastodon_rails_token(repo):
    # Access token for the deploy's admin (admin@localhost), made with Doorkeeper in a Rails runner
    r = subprocess.run(["docker", "compose", "exec", "-T", "web", "bin/rails", "runner", _MASTODON_TOKEN_RB],
                       cwd=repo, capture_output=True, text=True)
    m = re.search(r"TRIFIX_TOKEN=(\S+)", r.stdout)
    if not m:
        raise RuntimeError(f"mastodon: no token from rails runner (exit {r.returncode}): {r.stderr[-400:]}")
    print("→ [deploy.py] mastodon: token issued with Doorkeeper (scopes incl. push)", flush=True)
    print(f"   Token: {m.group(1)}", flush=True)
    _LAST_MASTODON_TOKEN[0] = f"Token: {m.group(1)}"
    return {"access_token": m.group(1)}


_LAST_MASTODON_TOKEN = [""]


@contextlib.contextmanager
def _project_hooks(project):
    if project == "kafka-rest":
        _kafka_reset(_module("kafka-rest"))
        yield
        return
    if project == "mastodon":
        mod = _module("mastodon")
        # The script re-clones over the old checkout without stopping the stack, whose Postgres data is a
        # bind mount inside that checkout (./postgres14): take the old stack down with its volumes first
        if os.path.isfile(os.path.join(mod.PROJECT_DIR, "docker-compose.yml")):
            subprocess.run(["docker", "compose", "down", "-v", "--remove-orphans"], cwd=mod.PROJECT_DIR,
                           capture_output=True, text=True)
            fix_perms(mod.PROJECT_DIR)
        orig_sub, orig_run, orig_oauth = mod.subprocess, mod.run, mod.mastodon_oauth_flow
        mod.subprocess = _LinuxSed()

        def oauth_once(*a, **kw):
            # main() ends with a second OAuth call whose arguments are tuples (trailing commas at
            # `admin_email = "admin@localhost",` etc.) and crashes with "'tuple' object has no attribute
            if any(isinstance(v, tuple) for v in list(a) + list(kw.values())):
                return None
            try:
                return orig_oauth(*a, **kw)
            except Exception as e:
                # Mastodon >= 4.3 dropped the OAuth password grant ("unsupported_grant_type"), the only way
                # the script gets a token. Issue one for the same admin directly through Doorkeeper instead.
                if "unsupported_grant_type" not in str(e):
                    raise
                return _mastodon_rails_token(mod.PROJECT_DIR)
        mod.mastodon_oauth_flow = oauth_once

        def run_patched(cmd, *a, **kw):
            if list(cmd[:2]) == ["docker-compose", "up"]:
                _debian_archive_fix(mod.PROJECT_DIR)
                _mastodon_encryption_keys(mod.PROJECT_DIR)
            return orig_run(_compose_v2(cmd), *a, **kw)
        mod.run = run_patched

        # The per-issue setup hooks (api_dep_setup/mastodon.py) `docker exec` into "mastodon-docker-web-1",
        # the container name on the benchmark authors' machine; here compose names it after the checkout
        issues = mod.mastodon_isuue
        orig_issue_run = issues.run

        def issue_run(cmd, *a, **kw):
            fixed = []
            for c in cmd:  # mastodon-docker-web-1, mastodon-docker-db-1, ...
                m = re.fullmatch(r"mastodon-docker-(\w+)-1", c)
                if m:
                    c = subprocess.run(["docker", "compose", "ps", "-q", m.group(1)], cwd=mod.PROJECT_DIR,
                                       capture_output=True, text=True).stdout.strip() or f"mastodon-{m.group(1)}-1"
                fixed.append(c)
            return orig_issue_run(fixed, *a, **kw)
        issues.run = issue_run
        try:
            yield
        finally:
            mod.subprocess, mod.run, mod.mastodon_oauth_flow = orig_sub, orig_run, orig_oauth
            issues.run = orig_issue_run
        return
    if project == "envirocar-server":
        # its deploy runs `up --build` over the old stack: MongoDB's named volume (users, tracks, groups)
        # would survive into the next deploy. Take it down with its volumes first.
        mod = _module("envirocar-server")
        if os.path.isfile(os.path.join(mod.DOCKER_ROOT, "docker-compose.yml")):
            subprocess.run(mod.find_compose_cmd() + ["down", "-v", "--remove-orphans"], cwd=mod.DOCKER_ROOT,
                           capture_output=True, text=True)
        yield
        return
    if project == "dolibarr":
        mod = _module("dolibarr")
        # php:7.4-apache is Debian 11 (bullseye), whose support ended in 2026: deb.debian.org now
        # returns 404 for its security packages and the image build fails. Use archive.debian.org.
        if "archive.debian.org" not in mod.DOCKERFILE_CONTENT:
            mod.DOCKERFILE_CONTENT = mod.DOCKERFILE_CONTENT.replace(
                "RUN apt-get update",
                'RUN printf "deb http://archive.debian.org/debian bullseye main\\n'
                'deb http://archive.debian.org/debian-security bullseye-security main\\n" > /etc/apt/sources.list\n\n'
                "RUN apt-get update", 1)
        # the module's error path calls pretty_step(..., file=sys.stderr), which pretty_step does not
        # accept, so the real launch error was hidden behind a TypeError
        _ps = mod.pretty_step
        mod.pretty_step = lambda msg, *a, file=None, **kw: _ps(msg, *a, **kw)
        yield
        _dolibarr_install(mod)  # after the benchmark's build + `up`
        return
    if project != "awx":
        yield
        return
    mod = _module("awx")
    original_wait = mod.wait_for_awx
    mod.wait_for_awx = _awx_wait(mod)
    try:
        with _awx_hooks():
            yield
    finally:
        mod.wait_for_awx = original_wait


@contextlib.contextmanager
def _awx_hooks():
    _awx_reset_db()
    user, _, password = (SERVICES["awx"].get("auth") or "admin:password").partition(":")
    stop = threading.Event()
    t = threading.Thread(target=_awx_init_when_up, args=(user, password, stop), daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join(timeout=900)  # let a running migrate finish before the service is used


def _run_main(mod, sha, issue, action):
    # Call the deploy module's main(), capturing its output and surviving the sys.exit() that clone_only ends with
    cwd = os.getcwd()
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            try:
                mod.main(sha, int(issue), action)
            except SystemExit as e:
                if e.code not in (None, 0):
                    raise
    finally:
        os.chdir(cwd)
        sys.stdout.write(buf.getvalue())  # also when the script failed: its output says why
        sys.stdout.flush()
    return buf.getvalue()


def _wait_ready(url, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            r = requests.get(url, timeout=5)
            if r.status_code < 500:
                return True
        except requests.RequestException:
            pass
        time.sleep(3)
    return False


def resolve_sha(project, issue, state, sha=None, patch=None):
    # patch: the benchmark's patch number (1-based, like Defects4REST's `--patched N`)
    if state == "custom":
        if not sha:
            raise SystemExit("custom state needs --sha")
        return sha
    info = bug_info(project, issue)
    if state == "buggy":
        return info["buggy"]
    if state == "patched":
        patches = info["patched"]
        if patch is None:
            return patches[-1]
        if not 1 <= patch <= len(patches):
            raise SystemExit(f"{project}#{issue} has {len(patches)} patch(es); --patch {patch} is out of range")
        return patches[patch - 1]
    raise SystemExit(f"unknown state {state}")


MIRRORS = os.path.join(HERE, "work", "mirrors")


def _git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def mirror_with(project, sha):
    # A local bare copy of the project's upstream repo that also contains `sha`
    mod = _module(project)
    upstream = mod.REPO_URL
    path = os.path.join(MIRRORS, f"{project.lower()}.git")
    if not os.path.isdir(path):
        os.makedirs(MIRRORS, exist_ok=True)
        print(f"[deploy.py] making a local mirror of {upstream} (once per project) …", flush=True)
        r = _git("clone", "--bare", "-q", upstream, path)
        if r.returncode:
            raise RuntimeError(f"mirror clone failed: {r.stderr.strip()[:300]}")
    branch = f"refs/heads/trifix/{sha[:12]}"
    if _git("rev-parse", "-q", "--verify", branch, cwd=path).returncode:
        if _git("cat-file", "-e", f"{sha}^{{commit}}", cwd=path).returncode:
            print(f"[deploy.py] fetching {sha[:10]} from {upstream} (not on any branch) …", flush=True)
            r = _git("fetch", "-q", upstream, sha, cwd=path)
            if r.returncode:
                raise RuntimeError(f"GitHub doesn't serve {sha[:10]}: {r.stderr.strip()[:300]}")
        _git("update-ref", branch, sha, cwd=path)
    return path


@contextlib.contextmanager
def _repo_override(mod, state, repo):
    # Clone from `repo` (a local path or a git URL; None = the project's upstream) for this one call only, so later ...
    original = mod.REPO_URL
    if repo:
        is_url = repo.startswith(("http://", "https://", "git@", "ssh://"))
        mod.REPO_URL = repo if is_url else os.path.abspath(os.path.expanduser(repo))
    try:
        yield
    finally:
        mod.REPO_URL = original


# --- podman: its deploy script differs from the others in three ways ---
# 1. it must run as root (it checks geteuid and installs the binaries to /usr): we run its main()
def _podman_stop_service():
    subprocess.run(["sudo", "pkill", "-f", "podman system service"], capture_output=True)
    time.sleep(1)


def _podman_reset_storage():
    # Empty root podman storage (images, containers, volumes, pods, networks), so each deploy, i.e
    if subprocess.run(["sudo", "sh", "-c", "command -v podman"], capture_output=True).returncode == 0:
        r = subprocess.run(["sudo", "podman", "system", "reset", "--force"], capture_output=True, text=True)
        print(f"→ [deploy.py] podman storage reset (exit {r.returncode})", flush=True)


def _run_main_podman(mod, src, sha, issue):
    _podman_stop_service()
    _podman_reset_storage()
    clone_dir = os.path.abspath(_proj_dir(mod))
    if "temp_project_data" not in clone_dir.split(os.sep):  # never rm -rf anything else as root
        raise SystemExit(f"refusing to remove unexpected podman clone dir {clone_dir}")
    subprocess.run(["sudo", "rm", "-rf", clone_dir], check=True)
    port = SERVICES["podman"]["url"].rsplit(":", 1)[1]
    # the script starts the API server with a hard-coded tcp:127.0.0.1:8082 (kafka-rest's port);
    # rewrite that one argument so it starts on our port instead
    code = (f"import sys, subprocess; sys.path.insert(0, {os.path.join(HERE, 'src')!r}); import deploy; m = deploy._module('podman'); "
            f"_P = subprocess.Popen; "
            f"subprocess.Popen = lambda a, *x, **k: _P([s.replace('127.0.0.1:8082', '127.0.0.1:{port}') "
            f"if isinstance(s, str) else s for s in a] if isinstance(a, list) else a, *x, **k); "
            f"m.REPO_URL = {src!r}; m.main({sha!r}, {int(issue)}, 'deploy')")
    print(f"→ [deploy.py] podman's deploy runs as root (sudo may ask for your password)", flush=True)
    # root clones from a mirror/partial repo owned by this user: tell git that's fine
    git_env = ["GIT_CONFIG_COUNT=1", "GIT_CONFIG_KEY_0=safe.directory", "GIT_CONFIG_VALUE_0=*"]
    r = subprocess.run(["sudo", "env", f"PATH={os.environ.get('PATH', '')}", *git_env, sys.executable, "-c", code])
    if r.returncode:
        raise SystemExit(f"podman deploy exited with {r.returncode}")
    print(f"→ [deploy.py] podman API server on 127.0.0.1:{port}", flush=True)
    return ""


# --- seaweedfs: the benchmark's script checks out the bug's commit but then runs a compose file
# downloaded from master whose services all use `chrislusf/seaweedfs` with NO tag (= latest), so
SEAWEED_BUILD = os.path.join(HERE, "work", "seaweedfs-build")
SEAWEED_COMPOSE = """\
services:
  master:
    image: {image}
    ports: ["9333:9333", "19333:19333", "9324:9324"]
    command: 'master -ip=master -ip.bind=0.0.0.0 -metricsPort=9324'
  volume:
    image: {image}
    ports: ["8080:8080", "18080:18080", "9325:9325"]
    command: 'volume -ip=volume -mserver="master:9333" -ip.bind=0.0.0.0 -port=8080 -metricsPort=9325'
    depends_on: [master]
  filer:
    image: {image}
    ports: ["8888:8888", "18888:18888", "9326:9326"]
    command: 'filer -ip=filer -master="master:9333" -ip.bind=0.0.0.0 -metricsPort=9326'
    tty: true
    stdin_open: true
    depends_on: [master, volume]
  s3:
    image: {image}
    ports: ["8333:8333", "9327:9327"]
    command: 's3 -filer="filer:8888" -ip.bind=0.0.0.0 -metricsPort=9327'
    depends_on: [master, volume, filer]
  webdav:
    image: {image}
    ports: ["7333:7333"]
    command: 'webdav -filer="filer:8888"'
    depends_on: [master, volume, filer]
"""


def seaweed_image(repo, sha):
    # Build the `weed` binary of `repo` (checked out at `sha`) into image trifix/seaweedfs:<sha12>, once per commit
    image = f"trifix/seaweedfs:{sha[:12]}"
    if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0:
        return image
    out = os.path.join(SEAWEED_BUILD, sha[:12])
    os.makedirs(out, exist_ok=True)
    print(f"→ [deploy.py] building seaweedfs {sha[:10]} from source (go build ./weed) …", flush=True)
    env = dict(os.environ, CGO_ENABLED="0", GOTOOLCHAIN="local")
    r = subprocess.run(["go", "build", "-ldflags=-checklinkname=0", "-o", os.path.join(out, "weed"), "./weed"],
                       cwd=repo, env=env, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"seaweedfs build failed at {sha[:10]}:\n{r.stderr[-3000:]}")
    with open(os.path.join(out, "Dockerfile"), "w") as f:
        f.write("FROM alpine:3.20\nCOPY weed /usr/bin/weed\nENTRYPOINT [\"/usr/bin/weed\"]\n")
    r = subprocess.run(["docker", "build", "-q", "-t", image, out], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"seaweedfs image build failed: {r.stderr[-2000:]}")
    print(f"→ [deploy.py] built image {image}", flush=True)
    return image


def _seaweed_compose(cmd_tail, compose):
    return subprocess.run(["docker", "compose", "-f", compose, "-p", "seaweedfs", *cmd_tail],
                          capture_output=True, text=True)


def _run_main_seaweedfs(mod, src, sha, issue):
    repo = _proj_dir(mod)
    compose = os.path.join(repo, mod.COMPOSE_FILE)
    if os.path.isfile(compose):  # previous version: stop it and drop its data (clean state)
        _seaweed_compose(["down", "-v", "--remove-orphans"], compose)
    if os.path.isdir(repo):
        fix_perms(repo)
        shutil.rmtree(repo)
    for args in (["clone", "-q", src, repo], ["-C", repo, "checkout", "-q", sha]):
        r = subprocess.run(["git", "-c", "safe.directory=*", *args], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"git {args[0]} failed: {r.stderr.strip()[:300]}")
    image = seaweed_image(repo, sha)
    with open(compose, "w") as f:
        f.write(SEAWEED_COMPOSE.format(image=image))
    r = _seaweed_compose(["up", "-d"], compose)
    if r.returncode:
        raise SystemExit(f"seaweedfs compose up failed: {r.stderr[-1500:]}")
    print(f"→ [deploy.py] SeaweedFS {sha[:10]} is up (image {image})", flush=True)
    mod.run_issue_hook(int(issue), {"s3_url": "http://localhost:8333", "issue_id": int(issue)},
                       issues_module=mod.seaweedfs_issues)  # the benchmark's per-issue setup, if any
    return ""


def checkout(project, issue, state, repo=None, sha=None):
    # Clone + checkout only (no build, no container)
    mod = _module(project)
    fix_perms(_proj_dir(mod))
    with _repo_override(mod, state, repo):
        _run_main(mod, resolve_sha(project, issue, state, sha), issue, "clone_only")
    return _proj_dir(mod)


# The fixed version is normally the LAST patch commit the benchmark CSV lists. Neither "last listed" nor
# "newest" is always the complete fix (podman#17778's newest patch is a later revert of the fix), so
FIXED_PATCH = {
    # CSV order: a69271d, 5444817, 5146abb, 5e61666, 5cc0bd0. The last listed, 5cc0bd0 (merge of PR #33693),
    # fixes only invoices; 5e61666 "Propagate fix #33689 to other objects", 3 minutes later and a
    ("dolibarr", 33689): "5e616669b6",
}


def deploy(project, issue, state, repo=None, sha=None, base_url=None, wait=True, patch=None):
    # Deploy the service in the given state
    mod = _module(project)
    fix_perms(_proj_dir(mod))
    if state == "patched" and patch is None and (project.lower(), int(issue)) in FIXED_PATCH:
        prefix = FIXED_PATCH[(project.lower(), int(issue))]
        candidates = [s for s in bug_info(project, issue)["patched"] if s.startswith(prefix)]
    elif state == "patched" and patch is None:
        # Default: the last patch. Some patch SHAs exist only in a pull request and can't be
        # checked out from a clone (restcountries#199, flowable-engine#3003); then try the
        candidates = list(reversed(bug_info(project, issue)["patched"]))
    else:
        candidates = [resolve_sha(project, issue, state, sha, patch)]
    out, errors = None, []
    for sha in candidates:
        # 1) as Defects4REST does it (clone upstream, check out the SHA); 2) if the SHA isn't on
        # any branch (pull-request-only commit), from a local mirror that has it fetched.
        sources = [repo] if repo else (["mirror"] if project in ("podman", "seaweedfs", "dolibarr")
                                       else [None, "mirror"])
        for source in sources:
            try:
                _remove_leftovers(project)  # e.g. a container left 'created' by a failed earlier start
                _free_port(project)  # another project's container still on this port (seen: flowable-rest)
                src = mirror_with(project, sha) if source == "mirror" else source
                if project in ("podman", "seaweedfs"):
                    src = src if src.startswith(("http://", "https://", "git@")) else os.path.abspath(src)
                    runner = _run_main_podman if project == "podman" else _run_main_seaweedfs
                    out = runner(mod, src, sha, issue)
                else:
                    with _repo_override(mod, state, src), _project_hooks(project):
                        out = _run_main(mod, sha, issue, "deploy")
                break
            except (Exception, SystemExit) as e:  # deploy scripts sys.exit(1) or raise on a failed checkout
                out = None  # set before a hook failed after main() (dolibarr install): still a failure
                errors.append(f"{sha[:10]} ({source or 'upstream'}): {str(e).strip()[:600] or type(e).__name__}")
                fix_perms(_proj_dir(mod))
                if source is None:
                    print(f"[deploy.py] {sha[:10]} could not be checked out from a plain clone; "
                          f"retrying from a mirror with the commit fetched", flush=True)
        if out is not None:
            break
        if len(candidates) > 1:
            print(f"[deploy.py] patch {sha[:10]} could not be deployed; trying the previous patch", flush=True)
    if out is None:
        raise SystemExit(f"{project}#{issue} ({state}): no commit could be deployed:\n  " + "\n  ".join(errors))
    if project.lower() != "mastodon":
        fix_perms(_proj_dir(mod))  # the build just ran as root again
    # (not mastodon: its live Postgres/Redis data are bind mounts inside the checkout, and re-owning them
    #  while running breaks both with "Permission denied"; the mastodon hook fixes perms after `down` instead)

    info = service_info(project, issue)
    url = base_url or info["url"]
    if not url:
        m = re.search(r"(?:available at|live at|running at|ready at):\s*(http://(?:localhost|127\.0\.0\.1):\d+\S*)", out)
        url = m.group(1) if m else None
    if not url:
        raise SystemExit(f"don't know the base URL for {project}; add it to SERVICES in deploy.py")
    if wait and not _wait_ready(url):
        raise SystemExit(f"{project}#{issue} ({state}) did not come up at {url}")
    if project == "envirocar-server":
        _envirocar_user(url, info["auth"]["headers"])
    auth = info["auth"]
    if SERVICES.get(project.lower(), {}).get("dynamic_auth"):
        auth = _dynamic_auth(project.lower(), url, out)
    return {"url": url, "auth": auth, "services": info["services"],
            "repo": _proj_dir(mod), "sha": sha, "state": state}


# containers a deploy script starts but its own stop() misses: flowable's stop() only removes
# 'flowable-rest-bug<N>-*' while its deploy names the container 'flowable-rest'; restcountries'
EXTRA_CONTAINERS = {"flowable-engine": ["flowable-rest"], "restcountries": ["restcountries-tomcat"]}


def _remove_leftovers(project):
    # Force-remove this project's known containers (running, stopped or only created)
    mod = _module(project)
    names = set(EXTRA_CONTAINERS.get(project, []))
    if getattr(mod, "CONTAINER_NAME", None):
        names.add(mod.CONTAINER_NAME)
    for name in sorted(names):
        r = subprocess.run(["docker", "rm", "-f", name], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            print(f"→ removed leftover container {name}", flush=True)


def _envirocar_user(url, headers):
    # Register the login user on a fresh enviroCar (its database starts empty), then check the login
    name, token = headers["X-User"], headers["X-Token"]
    body = {"name": name, "mail": f"{name}@example.org", "token": token}
    for _ in range(20):  # Jetty can answer before the API is fully up
        try:
            r = requests.post(f"{url}/users", json=body, timeout=20)
            ok = requests.get(f"{url}/users/{name}", headers=headers, timeout=20)
            if ok.status_code == 200:
                print(f"→ [deploy.py] enviroCar user '{name}' registered (POST /users {r.status_code}); login ok", flush=True)
                return
            last = f"POST /users {r.status_code} {r.text[:200]!r}; GET /users/{name} {ok.status_code}"
        except requests.RequestException as e:
            last = str(e)[:200]
        time.sleep(6)
    print(f"→ [deploy.py] WARNING: enviroCar login user not usable: {last}", flush=True)


def _dynamic_auth(project, url, out):
    # Log in to a fresh deployment whose token is issued per deploy
    root = url.rstrip("/")
    last = ""
    for _ in range(30):  # the API can lag behind the web server after a fresh start
        try:
            if project == "netbox":
                r = requests.post(f"{root}/api/users/tokens/provision/", timeout=30,
                                  json={"username": "admin", "password": "admin"})
                key = r.json().get("key") if r.status_code in (200, 201) else None
                if key:
                    auth = {"header": "Authorization", "value": f"Token {key}"}
                    check = f"{root}/api/status/"
                else:
                    last = f"token provision {r.status_code} {r.text[:200]!r}"
            elif project == "nocodb":
                key = None
                for prefix in ("/api/v1/auth/user", "/api/v1/db/auth/user"):  # newer / older versions
                    r = requests.post(f"{root}{prefix}/signin", json=NOCODB_LOGIN, timeout=30)
                    if r.status_code == 404:
                        continue
                    if r.status_code != 200:  # no user yet (this issue has no hook): sign up first
                        requests.post(f"{root}{prefix}/signup", json=NOCODB_LOGIN, timeout=30)
                        r = requests.post(f"{root}{prefix}/signin", json=NOCODB_LOGIN, timeout=30)
                    key = r.json().get("token") if r.status_code == 200 else None
                    last = f"{prefix}/signin {r.status_code} {r.text[:200]!r}"
                    break
                if key:
                    auth = {"header": "xc-auth", "value": key}
                    check = None
            elif project == "mastodon":
                # The benchmark's OAuth step asks for 'read write follow' only, so push endpoints (e.g.
                # #30103, /api/v1/push/subscription) answer 403 "outside the authorized scopes" to any
                try:
                    _mastodon_rails_token(_module("mastodon").PROJECT_DIR)
                    out = (out or "") + "\n" + _LAST_MASTODON_TOKEN[0]
                except Exception as e:
                    print(f"→ [deploy.py] mastodon: full-scope token failed ({str(e)[:150]}); using the deploy's",
                          flush=True)
                tokens = re.findall(r"Token:\s*([A-Za-z0-9_\-]{20,})", out or "")
                if not tokens:
                    raise SystemExit("mastodon: the deploy printed no access token (its OAuth step failed); "
                                     "see the deploy output above")
                auth = {"header": "Authorization", "value": f"Bearer {tokens[-1]}"}
                key, check = tokens[-1], f"{root}/api/v1/accounts/verify_credentials"
            if key:
                if check:
                    c = requests.get(check, headers={auth["header"]: auth["value"]}, timeout=30)
                    if project == "mastodon" and c.status_code == 403 and "pending approval" in c.text:
                        # versions whose registrations need approval leave the tootctl-created admin
                        # (and the hook-created users) pending: approve every pending account
                        r = subprocess.run(["docker", "compose", "exec", "-T", "web", "bin/tootctl", "accounts",
                                            "approve", "--all"], cwd=_module("mastodon").PROJECT_DIR,
                                           capture_output=True, text=True)
                        print(f"→ [deploy.py] mastodon: approved pending accounts (exit {r.returncode})", flush=True)
                        c = requests.get(check, headers={auth["header"]: auth["value"]}, timeout=30)
                    if c.status_code != 200:
                        raise SystemExit(f"{project}: login check {check} -> {c.status_code} {c.text[:200]!r}")
                print(f"→ [deploy.py] {project}: logged in ({auth['header']} header)", flush=True)
                return auth
        except requests.RequestException as e:
            last = str(e)[:200]
        time.sleep(10)
    raise SystemExit(f"{project}: could not get a login token: {last}")


def _free_port(project):
    # Remove any docker container publishing this project's port
    port = re.search(r":(\d+)", SERVICES.get(project, {}).get("url", "").split("//")[-1])
    if not port:
        return
    r = subprocess.run(["docker", "ps", "-a", "--filter", f"publish={port.group(1)}", "--format", "{{.Names}}"],
                       capture_output=True, text=True)
    for name in r.stdout.split():
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, text=True)
        print(f"→ removed container {name} (it held port {port.group(1)})", flush=True)


def stop(project):
    if project.lower() == "mastodon":
        # the script's stop() chdirs our process and calls `docker-compose` (a stub in some shells)
        d = _module("mastodon").PROJECT_DIR
        if os.path.isfile(os.path.join(d, "docker-compose.yml")):
            subprocess.run(["docker", "compose", "stop"], cwd=d, capture_output=True, text=True)
    else:
        _module(project).stop()
    _remove_leftovers(project)
    if project == "podman":
        _podman_stop_service()  # podman's stop() leaves the API server running


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("issue", type=int)
    ap.add_argument("state", choices=["buggy", "patched", "custom", "stop", "checkout"])
    ap.add_argument("--repo", help="local repo for custom state")
    ap.add_argument("--sha", help="commit for custom state")
    ap.add_argument("--base-url")
    ap.add_argument("--patch", type=int, help="patched state: benchmark patch number (default: the last one)")
    a = ap.parse_args()
    if a.state == "stop":
        stop(a.project)
    elif a.state == "checkout":
        print(checkout(a.project, a.issue, "buggy"))
    else:
        print(deploy(a.project, a.issue, a.state, repo=a.repo, sha=a.sha, base_url=a.base_url, patch=a.patch))
