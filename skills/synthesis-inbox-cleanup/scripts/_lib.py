#!/usr/bin/env python3
"""Shared logic for inbox-cleanup scripts (census / plan / apply / tail / purge).

ONE source of truth for credential loading, account configuration, header
parsing, and disposition resolution — so the dry-run plan and the executor
can never diverge.

Configuration:
  ~/.synthesis/inbox-cleanup/config.yaml  — account list, IMAP host, behavior
  ~/.synthesis/inbox-cleanup/rules.yaml   — sender rules, never_touch, subjects;
                                            read on first use (rules())

Credentials:
  macOS Keychain (service 'inbox-cleanup-imap', or whatever config.yaml sets)
  or the fallback file imap.secret beside config.yaml
  Never printed or logged.
"""
import imaplib, email, errno, subprocess, sys, os, socket, ssl, stat
from email.header import decode_header, make_header
from email.utils import parseaddr
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root or the installed runtime: holds synthesis/
try:
    from synthesis import yamlish  # noqa: E402
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

CONFIG_PATH = os.path.expanduser(
    os.environ.get(
        "SYNTHESIS_INBOX_CONFIG",
        "~/.synthesis/inbox-cleanup/config.yaml",
    )
)
MANIFEST_PATH = os.path.expanduser(
    os.environ.get(
        "SYNTHESIS_INBOX_RULES",
        "~/.synthesis/inbox-cleanup/rules.yaml",
    )
)
# The fallback password file: beside the config the engine loaded and sealed with it, never at a path of its own (H1-F4).
SECRET_PATH = os.path.join(os.path.dirname(os.path.abspath(CONFIG_PATH)), "imap.secret")


def _load_yaml(path, what):
    """The mapping a YAML file holds ({} for an empty one); where the file is missing, cannot be read, is no YAML the
    reader takes or holds no mapping, the run stops and says why."""
    if not os.path.exists(path):
        sys.exit(f"ERROR: {what} not found at {path}\n"
                 f"Run the installer first: scripts/install.sh")
    try:
        with open(path, encoding="utf-8") as fh:
            found = yamlish.load(fh.read(), source=path)
    except OSError as exc:
        sys.exit(f"ERROR: {what} at {path} cannot be read: {exc.strerror or exc}")
    except ValueError as exc:
        sys.exit(f"ERROR: {what} at {path} is not readable YAML: {exc}")
    if found is not None and not isinstance(found, dict):
        sys.exit(f"ERROR: {what} at {path} is not a mapping: its top level holds keys, as its template's does")
    return found or {}


CONFIG = _load_yaml(CONFIG_PATH, "config")
RULES = None  # the rules manifest, once rules() has read it

IMAP_CFG = CONFIG.get("imap", {})
HOST = IMAP_CFG.get("host", "imap.mail.me.com")
USER_CANDIDATES = IMAP_CFG.get("user_candidates", [])
KEYCHAIN_SERVICE = IMAP_CFG.get("keychain_service", "inbox-cleanup-imap")

if not USER_CANDIDATES:
    sys.exit(f"ERROR: config.yaml has no imap.user_candidates entries.\n"
             f"Edit {CONFIG_PATH} and add at least one account.")


def get_password():
    p = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
        capture_output=True, text=True)
    if p.returncode == 0 and p.stdout.strip():
        return p.stdout.strip()
    f = SECRET_PATH
    if os.path.exists(f):
        try:  # opened without waiting, so a named pipe there is refused below rather than waited on for ever
            fh = open(os.open(f, os.O_RDONLY | os.O_NONBLOCK), encoding="utf-8")
        except OSError as exc:
            sys.exit(f"ERROR: {f} cannot be read: {exc.strerror or exc}")
        with fh:
            mode = os.fstat(fh.fileno()).st_mode
            if not stat.S_ISREG(mode):
                sys.exit(f"ERROR: {f} is not a regular file, so no password is read from it")
            # Fail closed if the at-rest credential is readable by group/other.
            if mode & 0o077:
                sys.exit(f"ERROR: {f} is accessible to group/other "
                         f"(mode {oct(mode & 0o777)}). Run: chmod 600 {f}")
            return fh.read().strip()
    sys.exit(f"ERROR: no IMAP password (Keychain '{KEYCHAIN_SERVICE}' "
             f"or {f})")


def dec(s):
    try:
        return str(make_header(decode_header(s)))
    except Exception:
        return s or ""


def msg_fields(raw):
    msg = email.message_from_string(raw)
    name, addr = parseaddr(dec(msg.get("From", "")))
    addr = addr.lower()
    domain = addr.split("@")[-1] if "@" in addr else "(none)"
    subject = dec(msg.get("Subject", ""))
    return name, addr, domain, subject


def dom_match(domain, pat):
    return domain == pat or domain.endswith("." + pat)


def rules():
    """The rules manifest, read on first use and kept: a run that needs only config.yaml, as a scheduled purge does,
    never opens rules.yaml, and plan, apply, tail and the census read it before they connect, so a missing or broken
    manifest still stops them before any mail is read (H1-F4)."""
    global RULES
    if RULES is None:
        RULES = _load_yaml(MANIFEST_PATH, "rules manifest")
    return RULES


def _disp(s):
    if "disposition" in s:
        return s["disposition"]
    return rules().get("class_defaults", {}).get(s.get("class"), "keep")


def resolve(name, addr, domain, subject):
    """Return (disposition, reason). Precedence:
    never_touch > subject_rules > senders(address>domain>name) > class_defaults > unmatched(keep)."""
    nl, sl, manifest = (name or "").lower(), (subject or "").lower(), rules()
    nt = manifest.get("never_touch", {})
    if addr in [a.lower() for a in nt.get("addresses", [])]:
        return "keep", "never_touch"
    for d in nt.get("domains", []):
        if dom_match(domain, d):
            return "keep", "never_touch"
    for sr in manifest.get("subject_rules", []):
        c = sr.get("if", {})
        # Domain check: if domain is specified, it must match. Absent domain = any-sender rule.
        if "domain" in c and not dom_match(domain, c["domain"]):
            continue
        # Subject check: subject_contains is a substring match; subject_starts_with is a prefix match.
        # At least one of the two must be specified and must match. Both specified = both must match.
        sc = c.get("subject_contains", "").lower()
        ssw = c.get("subject_starts_with", "").lower()
        if not sc and not ssw:
            continue  # malformed rule (no subject operator)
        if sc and sc not in sl:
            continue
        if ssw and not sl.startswith(ssw):
            continue
        return sr["disposition"], "subject_rule"
    sset = manifest.get("senders", [])
    for s in sset:
        m = s.get("match", {})
        if "address" in m and m["address"].lower() == addr:
            return _disp(s), "sender:addr"
    for s in sset:
        m = s.get("match", {})
        if "domain" in m and dom_match(domain, m["domain"]):
            return _disp(s), "sender:dom"
    for s in sset:
        m = s.get("match", {})
        if "name" in m and m["name"].lower() in nl:
            return _disp(s), "sender:name"
    return "keep", "unmatched"


SYSTEM_CA_FILES = ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt")


def _root_owned(path):
    """The real path of a regular file that root owns, with every folder above it, and that neither this user nor its
    groups can write: what the system installed, which no program of an agent's can change. '' for any other."""
    real = spot = os.path.realpath(path)
    if not os.path.isfile(real):
        return ""
    while True:
        try:
            if os.lstat(spot).st_uid or os.access(spot, os.W_OK):
                return ""
        except OSError:
            return ""
        if os.path.dirname(spot) == spot:
            return real
        spot = os.path.dirname(spot)


def _ca_file():
    """The CA bundle the engine verifies with: certifi's where it is importable, else the operating system's own
    (macOS's /etc/ssl/cert.pem), whichever comes first of those that no agent can change; '' for none. `python3 -s`
    leaves out the user's own site folder, where `pip3 install --user` puts certifi, and a bundle there is the user's
    to rewrite (2026-11-18: under -s every connection fell back to a default store python.org's Python ships empty)."""
    named = []
    try:
        import certifi
        named.append(certifi.where())
    except ImportError:
        pass
    return next((real for real in map(_root_owned, named + list(SYSTEM_CA_FILES)) if real), "")


def _ssl_context():
    """Verifying TLS context (certificate chain and host name), never an unverified one. The python.org macOS Python
    ships without a usable CA store, so `ssl.create_default_context()` alone fails to verify: the context loads the
    bundle `_ca_file` names, and the interpreter's default store only where no such bundle is there."""
    found = _ca_file()
    return ssl.create_default_context(cafile=found) if found else ssl.create_default_context()


# The longest the engine waits on the IMAP server in one socket operation: the connect, the TLS handshake, and each read
# and write (H1-F4). It bounds each operation, never a whole command: a read returns once a whole TLS record (at most
# 16 KiB) has arrived, so a large fetch on a slow link meets it only if one record takes that long to arrive.
# references/pitfalls.md says how the figure was chosen.
IMAP_TIMEOUT = 120  # seconds


class _Bounded(imaplib.IMAP4_SSL):
    """imaplib's TLS connection, its socket opened with IMAP_TIMEOUT, which every operation on the socket keeps. Through
    the methods imaplib does all its input and output with, an operation the server leaves unanswered that long ends the
    run with one line, so a connection that died without a reset never holds a run, or a scheduled job, for ever. No
    script uses IDLE, whose reads time out by design: on this class its first such timeout would end the run."""

    def open(self, *args, **kwargs):
        _answered(super().open, *args, **kwargs)

    def read(self, size):
        return _answered(super().read, size)

    def readline(self):
        return _answered(super().readline)

    def send(self, data):
        return _answered(super().send, data)


def _answered(call, *args, **kwargs):
    """What `call` returns; where the server leaves it unanswered, for IMAP_TIMEOUT or until the system gives up a
    connect (macOS does at 75 s), the one line the run ends with."""
    try:
        return call(*args, **kwargs)
    except (socket.timeout, TimeoutError) as exc:  # one class from Python 3.10; 3.9 raises the system's give-up as the second
        waited = "before the system gave up on it" if exc.errno == errno.ETIMEDOUT else f"in {IMAP_TIMEOUT:g} s"
        sys.exit(f"ERROR: no answer from {HOST} {waited}, so the connection is taken as dead and this run stops here; "
                 "the next run starts afresh")


def connect(readonly=True, *, select_inbox=True):
    """Return an authenticated connection, selecting INBOX unless the caller selects and checks its own folders."""
    pw = get_password()
    try:
        M = _Bounded(HOST, ssl_context=_ssl_context(), timeout=IMAP_TIMEOUT)
    except ssl.SSLCertVerificationError as e:
        sys.exit(f"ERROR: TLS certificate verification failed for {HOST}: {e}\n"
                 f"The engine verifies against certifi's bundle where it is importable and root-owned, else the "
                 f"system's root-owned bundle ({', '.join(SYSTEM_CA_FILES)}), else Python's default store; it found "
                 f"{_ca_file() or 'none of those bundles'}. It never connects unverified.")
    last = None
    for u in USER_CANDIDATES:
        try:
            status, _ = M.login(u, pw)
            if status != "OK":
                raise imaplib.IMAP4.error(f"IMAP LOGIN returned {status}")
        except imaplib.IMAP4.error as e:
            last = e
            continue
        if select_inbox:
            try:
                status, _ = M.select("INBOX", readonly=readonly)
                if status != "OK":
                    raise imaplib.IMAP4.error(f"IMAP SELECT returned {status}")
            except imaplib.IMAP4.error as exc:
                try:
                    M.logout()
                except (imaplib.IMAP4.error, OSError, SystemExit):
                    pass
                sys.exit(f"ERROR: cannot select INBOX after login: {exc}")
        return M, u
    sys.exit(f"ERROR: IMAP login failed for each of the {len(USER_CANDIDATES)} account names in config.yaml: {last}")
