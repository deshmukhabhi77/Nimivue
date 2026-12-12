#!/usr/bin/env python3
"""Bounded HTTPS retries, verified local reuse and atomic hash-checked downloads."""
import contextlib
import email.utils
import hashlib
import http.client
import io
import os
import pathlib
import re
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

RETRY_HTTP = {408, 425, 429, 500, 502, 503, 504}
ATTEMPTS = 5
MAX_WAIT = 120
NETWORK_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException)
MAVEN_CENTRAL_ORIGINS = (
    "https://repo.maven.apache.org/maven2/",
    "https://repo1.maven.org/maven2/",
)


def maven_artifact_urls(coordinate, repository, extension="aar"):
    """Use both official Central endpoints for the same pinned artifact bytes."""
    parts = coordinate.split(":")
    if len(parts) != 3 or any(not re.fullmatch(r"[A-Za-z0-9_.-]+", x) for x in parts):
        raise ValueError("Invalid Maven coordinate")
    if extension not in {"aar", "jar", "pom"}:
        raise ValueError("Unsupported Maven artifact extension")
    group, artifact, version = parts
    suffix = "/".join((group.replace(".", "/"), artifact, version,
                       f"{artifact}-{version}.{extension}"))
    repository = repository.rstrip("/") + "/"
    origins = (repository, *(x for x in MAVEN_CENTRAL_ORIGINS if x != repository)) \
        if repository in MAVEN_CENTRAL_ORIGINS else (repository,)
    return [origin + suffix for origin in origins]


def sha_file(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def valid(path, sha, limit, exact_size):
    if not path.is_file() or path.is_symlink():
        return False
    size = path.stat().st_size
    return 0 < size <= limit and (exact_size is None or size == exact_size) and sha_file(path) == sha


def copy_verified(source, destination, sha, limit, exact_size):
    # No partial or unchecked bytes ever become the final file.
    fd, name = tempfile.mkstemp(prefix=destination.name + ".", suffix=".part", dir=destination.parent)
    temp = pathlib.Path(name)
    try:
        digest = hashlib.sha256()
        size = 0
        with os.fdopen(fd, "wb") as output:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                size += len(block)
                if size > limit:
                    raise ValueError("Download exceeded pinned size limit")
                output.write(block)
                digest.update(block)
        if not size or (exact_size is not None and size != exact_size) or digest.hexdigest() != sha:
            raise ValueError("Downloaded content differs from reviewed size or SHA-256")
        os.replace(temp, destination)
    finally:
        temp.unlink(missing_ok=True)


def retry_delay(error, attempt):
    delay = min(2 ** (attempt + 1), 30)
    value = error.headers.get("Retry-After", "") if getattr(error, "headers", None) else ""
    if value:
        try:
            seconds = max(0, int(value))
        except ValueError:
            try:
                seconds = max(0, int(email.utils.parsedate_to_datetime(value).timestamp() - time.time() + 1))
            except (ValueError, TypeError, OverflowError):
                seconds = 0
        delay = max(delay, seconds)
    # Do not retry earlier than a server's requested interval.
    return delay if delay <= MAX_WAIT else None


def ensure_verified_file(destination, sha, limit, urls, exact_size=None, candidates=(),
                         opener=urllib.request.urlopen, sleep=time.sleep):
    destination = pathlib.Path(destination)
    if not re.fullmatch(r"[0-9a-f]{64}", sha) or limit <= 0 or (exact_size is not None and not 0 < exact_size <= limit):
        raise ValueError("Invalid pinned input integrity metadata")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.is_symlink():
        if not valid(destination, sha, limit, exact_size):
            raise ValueError("Existing destination fails pinned integrity verification")
        return
    for candidate in candidates:
        candidate = pathlib.Path(candidate)
        if valid(candidate, sha, limit, exact_size):
            with candidate.open("rb") as source:
                copy_verified(source, destination, sha, limit, exact_size)
            print("Reused hash-verified local input:", destination.name)
            return
    last_error = None
    for url in dict.fromkeys(urls):
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Only approved HTTPS artifact origins are accepted")
        label = parsed.hostname + parsed.path
        for attempt in range(ATTEMPTS):
            req = urllib.request.Request(url, headers={"User-Agent": "Nimivue-native-review"})
            try:
                with opener(req, timeout=90) as source:
                    if urllib.parse.urlsplit(source.geturl()).scheme != "https":
                        raise ValueError("Artifact redirected away from HTTPS")
                    copy_verified(source, destination, sha, limit, exact_size)
                print("Downloaded and verified", destination.name, "from", label)
                return
            except urllib.error.HTTPError as exc:
                last_error = "HTTP " + str(exc.code)
                delay = retry_delay(exc, attempt)
                exc.close()
                if exc.code not in RETRY_HTTP or delay is None or attempt + 1 == ATTEMPTS:
                    print("Origin unavailable:", label, last_error)
                    break
            except NETWORK_ERRORS as exc:
                last_error = type(exc).__name__
                delay = min(2 ** (attempt + 1), 30)
                if attempt + 1 == ATTEMPTS:
                    print("Origin unavailable:", label, last_error)
                    break
            # Integrity failures are ValueError, deliberately not retried or waived.
            print("Transient download failure:", label, last_error, "retry in", delay, "seconds")
            sleep(delay)
    raise RuntimeError("No verified artifact could be fetched for " + destination.name + ": " + str(last_error))


class Response(io.BytesIO):
    def geturl(self):
        return "https://example.invalid/artifact"


class Tests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.destination = pathlib.Path(self.root.name) / "result"
        self.payload = b"verified native artifact"
        self.sha = hashlib.sha256(self.payload).hexdigest()
        self.url = "https://example.invalid/artifact"

    def check(self, opener, sleeps, candidates=(), urls=None):
        ensure_verified_file(self.destination, self.sha, len(self.payload), urls or [self.url],
                             exact_size=len(self.payload), candidates=candidates, opener=opener, sleep=sleeps.append)

    def test_http_429_retry_after_and_atomic_success(self):
        calls = []
        sleeps = []
        def opener(req, timeout):
            calls.append(req.full_url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "rate limited", {"Retry-After": "7"}, None)
            return Response(self.payload)
        self.check(opener, sleeps)
        self.assertEqual(sleeps, [7])
        self.assertEqual(self.destination.read_bytes(), self.payload)
        self.assertEqual(len(list(self.destination.parent.iterdir())), 1)

    def test_exponential_retry(self):
        calls = []
        sleeps = []
        def opener(req, timeout):
            calls.append(1)
            if len(calls) < 3:
                raise urllib.error.URLError("temporary failure")
            return Response(self.payload)
        self.check(opener, sleeps)
        self.assertEqual(sleeps, [2, 4])

    def test_hash_mismatch_no_partial(self):
        with self.assertRaises(ValueError):
            self.check(lambda req, timeout: Response(b"x" * len(self.payload)), [])
        self.assertFalse(self.destination.exists())
        self.assertEqual(list(self.destination.parent.iterdir()), [])

    def test_use_verified_cache(self):
        cached = self.destination.parent / "cached"
        cached.write_bytes(self.payload)
        def forbidden(*args, **kwargs):
            raise AssertionError("Network should not be used")
        self.check(forbidden, [], [cached])
        self.assertEqual(self.destination.read_bytes(), self.payload)

    def test_fallback_exact_bytes(self):
        def opener(req, timeout):
            if req.full_url == self.url:
                raise urllib.error.HTTPError(req.full_url, 404, "not found", {}, None)
            return Response(self.payload)
        self.check(opener, [], urls=[self.url, "https://mirror.invalid/artifact"])
        self.assertEqual(self.destination.read_bytes(), self.payload)

    def test_bounded_retry(self):
        calls = []
        sleeps = []
        def opener(req, timeout):
            calls.append(1)
            raise urllib.error.HTTPError(req.full_url, 503, "unavailable", {}, None)
        with self.assertRaises(RuntimeError):
            self.check(opener, sleeps)
        self.assertEqual(len(calls), ATTEMPTS)
        self.assertEqual(sleeps, [2, 4, 8, 16])
        self.assertFalse(self.destination.exists())

    def test_exhausted_429_uses_verified_central_fallback(self):
        urls = maven_artifact_urls("app.cash.quickjs:quickjs-android:0.9.2",
                                   MAVEN_CENTRAL_ORIGINS[0])
        calls, sleeps = [], []
        def opener(req, timeout):
            calls.append(req.full_url)
            if req.full_url == urls[0]:
                raise urllib.error.HTTPError(req.full_url, 429, "rate limited", {}, None)
            return Response(self.payload)
        self.check(opener, sleeps, urls=urls)
        self.assertEqual(calls, [urls[0]] * ATTEMPTS + [urls[1]])
        self.assertEqual(sleeps, [2, 4, 8, 16])
        self.assertEqual(self.destination.read_bytes(), self.payload)

    def test_corrupt_fallback_is_rejected(self):
        urls = maven_artifact_urls("app.cash.quickjs:quickjs-android:0.9.2",
                                   MAVEN_CENTRAL_ORIGINS[0])
        def opener(req, timeout):
            if req.full_url == urls[0]:
                raise urllib.error.HTTPError(req.full_url, 429, "rate limited",
                                             {"Retry-After": "600"}, None)
            return Response(b"x" * len(self.payload))
        with self.assertRaises(ValueError):
            self.check(opener, [], urls=urls)
        self.assertFalse(self.destination.exists())
        self.assertEqual(list(self.destination.parent.iterdir()), [])

    def test_non_central_repository_is_not_mirrored(self):
        self.assertEqual(maven_artifact_urls("com.github.owner:repo:1.0", "https://www.jitpack.io/"),
                         ["https://www.jitpack.io/com/github/owner/repo/1.0/repo-1.0.aar"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv) >= 5:
        path, sha, size, *urls = sys.argv[1:]
        ensure_verified_file(path, sha, int(size), urls, exact_size=int(size))
    else:
        raise SystemExit("Usage: nimivue_resilient_download.py DEST SHA256 SIZE HTTPS_URL [HTTPS_URL ...]")
