#!/usr/bin/env python3
"""Retry transient Gradle transport failures, not build or integrity failures."""
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest

ORIGINS = {
    "primary": "https://repo.maven.apache.org/maven2/",
    "alternate": "https://repo1.maven.org/maven2/",
}
DELAYS = (30, 60, 120)
HTTP = re.compile(r"Could not (?:GET|HEAD) 'https://[^'\r\n]+'.*Received status code (408|429|500|502|503|504)\b", re.I)
HARD = re.compile(
    r"dependency verification failed|checksum verification failed|checksum mismatch|"
    r"hash mismatch|signature verification failed|artifact integrity|"
    r"compilation failed|compilation error|could not compile initialization script|"
    r"startup failed|token recognition error|format violations|"
    r"spotless\w*.*formatting violations|assertionerror|"
    r"received status code (?:401|403)\b", re.I
)
AFTER = re.compile(r"\bRetry-After\s*[:=]\s*(\d+)\b", re.I)
CACHE_MISS = re.compile(
    r"no cached (?:version|resource|artifact|metadata)[^\r\n]*available for offline mode|"
    r"not available in offline mode|not available for offline mode", re.I
)

# This CI-only init script is loaded before settings plugins resolve. In
# particular, Foojay's Gson dependency must not depend on a redirect through
# the plugin portal when Maven Central is temporarily rate-limiting it.
INIT = r'''
import org.gradle.api.artifacts.repositories.MavenArtifactRepository

def allowed = [
    primary: "https://repo.maven.apache.org/maven2/",
    alternate: "https://repo1.maven.org/maven2/"
]
def selected = allowed[System.getenv("NIMIVUE_GRADLE_CENTRAL_ORIGIN")]
if (selected == null) {
    throw new GradleException("Unrecognized Nimivue Maven Central endpoint")
}
def selectedHost = new java.net.URI(selected).host
def central = { repo ->
    if (repo instanceof MavenArtifactRepository && repo.url != null) {
        def url = repo.url
        if (url.scheme == "https" &&
            (url.host in ["repo.maven.apache.org", "repo1.maven.org"]) &&
            (url.path in ["/maven2", "/maven2/"]) &&
            url.userInfo == null && url.query == null && url.fragment == null) {
            // Both paths above are valid Central paths; compare parsed hosts.
            // Avoid regex/GString interpolation and redundant repository mutation.
            if (url.host != selectedHost) {
                repo.setUrl(selected)
            }
        }
    }
}
gradle.beforeSettings { settings ->
    def plugins = settings.pluginManagement.repositories
    plugins.maven {
        name = "NimivueDirectCentralGson"
        url = selected
        content { includeGroup("com.google.code.gson") }
    }
    // buildSrc originally relies on Gradle's implicit plugin portal.
    // Preserve that portal when adding the narrowly filtered repository.
    if (settings.settingsDir.name == "buildSrc") {
        plugins.gradlePluginPortal()
    }
    plugins.all { repo -> central(repo) }
    settings.dependencyResolutionManagement.repositories.all { repo -> central(repo) }
}
gradle.settingsEvaluated { settings ->
    // Settings plugins have already resolved. Do not mutate their repositories here.
    settings.dependencyResolutionManagement.repositories.each { repo -> central(repo) }
}
gradle.beforeProject { project ->
    project.buildscript.repositories.all { repo -> central(repo) }
    project.repositories.all { repo -> central(repo) }
}
'''


def retry_decision(output, delay):
    """Retry only explicit transient HTTPS errors with a bounded wait."""
    if HARD.search(output):
        return False, 0, "nonretryable_build_or_integrity_error"
    codes = sorted(set(HTTP.findall(output)))
    if not codes:
        return False, 0, "nonretryable_failure"
    # Do not retry earlier than a numeric Retry-After printed by Gradle.
    # An unrecognized/date-based Retry-After is not safe to guess.
    requested = AFTER.findall(output)
    if "retry-after" in output.lower() and not requested:
        return False, 0, "retry_after_requires_manual_review"
    wait = max([delay, *(int(x) for x in requested)])
    if wait > 120:
        return False, 0, "retry_after_exceeds_budget"
    return True, wait, "transient_http_" + "_".join(codes)


def execute(args, initial, runner, sleeper, record):
    origin = initial
    for attempt in range(1, len(DELAYS) + 2):
        code, output = runner(args, origin)
        event = {"attempt": attempt, "origin": origin, "exit_code": code}
        if code == 0:
            event.update(status="success", retry=False)
            record(event)
            return 0, origin
        allowed, wait, reason = retry_decision(output, DELAYS[min(attempt - 1, len(DELAYS) - 1)])
        will_retry = allowed and attempt <= len(DELAYS)
        event.update(status=reason, retry=will_retry, delay_seconds=wait if will_retry else 0)
        record(event)
        if not will_retry:
            return code, origin
        print("Nimivue: transient dependency failure; retry in", wait,
              "seconds using the other official Central endpoint.", flush=True)
        sleeper(wait)
        origin = "alternate" if origin == "primary" else "primary"
    raise AssertionError("Retry budget unexpectedly exceeded")


def cache_first(args, origin, runner, record):
    """Read the restored cache first; only an explicit cache miss may go online."""
    code, output = runner(["--offline", *args], origin)
    fallback = code != 0 and not HARD.search(output) and bool(CACHE_MISS.search(output))
    record({"attempt": 0, "mode": "offline-cache", "origin": origin,
            "exit_code": code, "retry": fallback,
            "status": "cache_hit" if code == 0 else
                      "cache_miss" if fallback else "nonretryable_offline_failure"})
    if fallback:
        print("Nimivue: explicit cache miss; using bounded online recovery.", flush=True)
    return code, fallback


def main(stage, args):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", stage) or not args:
        raise SystemExit("Usage: nimivue_gradle_recovery.py STAGE GRADLE_ARGS...")
    if any(arg in ("--offline", "--refresh-dependencies") for arg in args):
        raise SystemExit("Offline and refresh policy is controlled by the recovery wrapper")
    evidence = Path(os.environ["NIMIVUE_GRADLE_RECOVERY_EVIDENCE"]).resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    preferred = evidence / "preferred-origin.txt"
    initial = preferred.read_text().strip() if preferred.exists() else "primary"
    if initial not in ORIGINS:
        raise SystemExit("Invalid recorded repository endpoint")
    history = []
    report = evidence / (stage + ".json")

    def record(event):
        history.append(event)
        report.write_text(json.dumps({"stage": stage, "attempts": history,
                                      "release_approved": False}, indent=2) + "\n")

    with tempfile.TemporaryDirectory(prefix="nimivue-gradle-init-") as tmp:
        init = Path(tmp) / "central.init.gradle"
        init.write_text(INIT)
        def runner(arguments, origin):
            # No cache purge, version substitution, certificate bypass, or
            # dependency-verification override. Both worktrees use this init.
            env = dict(os.environ, NIMIVUE_GRADLE_CENTRAL_ORIGIN=origin)
            tail = collections.deque(maxlen=3000)
            print("Nimivue:", stage, "Maven Central endpoint:", ORIGINS[origin], flush=True)
            with subprocess.Popen(["./gradlew", "--init-script", str(init), *arguments],
                                  env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace", bufsize=1) as process:
                for line in process.stdout:
                    print(line, end="", flush=True)
                    tail.append(line)
                code = process.wait()
            return code, "".join(tail)

        if os.environ.get("NIMIVUE_GRADLE_CACHE_FIRST") == "true":
            code, fallback = cache_first(args, initial, runner, record)
            if not fallback:
                if code == 0:
                    preferred.write_text(initial + "\n")
                return code
        code, used = execute(args, initial, runner, time.sleep, record)
        if code == 0:
            preferred.write_text(used + "\n")
        return code


def smoke_test():
    """Exercise the actual init script in Gradle 8.13, offline, on both routes."""
    wrapper = Path("./gradlew").resolve()
    if not wrapper.is_file():
        raise SystemExit("Run the initialization smoke test from the repository root")
    evidence = Path(os.environ["NIMIVUE_GRADLE_RECOVERY_EVIDENCE"]).resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    results = []
    # A dependency-free build checks real settings callbacks and repository
    # configuration without needing Maven, Android SDK or project plugins.
    with tempfile.TemporaryDirectory(prefix="nimivue-gradle-smoke-") as tmp:
        root = Path(tmp)
        init = root / "central.init.gradle"
        init.write_text(INIT)
        fixture = root / "fixture"
        fixture.mkdir()
        (fixture / "settings.gradle").write_text('''
pluginManagement {
    repositories {
        gradlePluginPortal()
        google()
        mavenCentral()
        maven { name = "FixtureJitPack"; url = uri("https://www.jitpack.io") }
    }
}
dependencyResolutionManagement {
    repositories {
        mavenCentral()
        google()
        maven { name = "FixtureLocal"; url = uri(new File(settingsDir, "mirror")) }
    }
}
rootProject.name = "nimivue-recovery-smoke"
def expected = System.getenv("NIMIVUE_GRADLE_CENTRAL_ORIGIN") == "alternate" ?
    "repo1.maven.org" : "repo.maven.apache.org"
def centralHosts = { rs ->
    rs.findAll { it.hasProperty("url") && (it.url.host in ["repo.maven.apache.org", "repo1.maven.org"]) }
      .collect { it.url.host }
}
assert pluginManagement.repositories.findByName("NimivueDirectCentralGson").url.host == expected
assert centralHosts(pluginManagement.repositories).size() == 2
assert centralHosts(pluginManagement.repositories).every { it == expected }
assert centralHosts(dependencyResolutionManagement.repositories) == [expected]
assert pluginManagement.repositories.findByName("FixtureJitPack").url.host == "www.jitpack.io"
assert dependencyResolutionManagement.repositories.findByName("FixtureLocal").url.scheme == "file"
assert pluginManagement.repositories.any { it.hasProperty("url") && it.url.host == "plugins.gradle.org" }
''')
        (fixture / "build.gradle").write_text('''
repositories { mavenCentral() }
tasks.register("verifyRecovery") {
    doLast {
        def expected = System.getenv("NIMIVUE_GRADLE_CENTRAL_ORIGIN") == "alternate" ?
            "repo1.maven.org" : "repo.maven.apache.org"
        assert project.repositories.findByName("MavenRepo").url.host == expected
        println("NIMIVUE_GRADLE_INIT_SMOKE_OK")
    }
}
''')
        # The real buildSrc has no explicit pluginManagement block. Check
        # that adding our filtered repository preserves the default portal.
        buildsrc = fixture / "buildSrc"
        buildsrc.mkdir()
        (buildsrc / "settings.gradle").write_text('''
rootProject.name = "nimivue-buildsrc-smoke"
assert pluginManagement.repositories.findByName("NimivueDirectCentralGson") != null
assert pluginManagement.repositories.any { it.hasProperty("url") && it.url.host == "plugins.gradle.org" }
''')
        (buildsrc / "build.gradle").write_text('repositories { mavenCentral() }\n')
        for origin in ORIGINS:
            print("Testing real Gradle initialization:", origin, flush=True)
            env = dict(os.environ, NIMIVUE_GRADLE_CENTRAL_ORIGIN=origin)
            completed = subprocess.run(
                [str(wrapper), "--project-dir", str(fixture), "--init-script", str(init),
                 "--offline", "--no-daemon", "--console=plain", "verifyRecovery"],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", timeout=300)
            print(completed.stdout, end="", flush=True)
            (evidence / ("init-smoke-" + origin + ".log")).write_text(completed.stdout)
            passed = completed.returncode == 0 and "NIMIVUE_GRADLE_INIT_SMOKE_OK" in completed.stdout
            results.append({"origin": origin, "passed": passed, "exit_code": completed.returncode})
            (evidence / "init-smoke.json").write_text(json.dumps(results, indent=2) + "\n")
            if not passed:
                raise SystemExit("Real Gradle initialization failed on " + origin)
    print("Both Gradle initialization routes passed the offline fixture.")


class Tests(unittest.TestCase):
    rate = ("Could not GET 'https://repo.maven.apache.org/maven2/com/google/code/gson/"
            "gson/2.10.1/gson-2.10.1.pom'. Received status code 429 from server: Too Many Requests")

    def test_exact_observed_failure(self):
        self.assertEqual(retry_decision(self.rate, 30), (True, 30, "transient_http_429"))

    def test_retry_after(self):
        self.assertEqual(retry_decision(self.rate + "\nRetry-After: 90", 30)[:2], (True, 90))
        self.assertFalse(retry_decision(self.rate + "\nRetry-After: 300", 30)[0])
        self.assertFalse(retry_decision(self.rate + "\nRetry-After: Wed, 16 Dec 2026", 30)[0])

    def test_integrity_failure_not_retried(self):
        self.assertFalse(retry_decision(self.rate + "\nDependency verification failed", 30)[0])

    def test_compile_and_nontransient_errors_not_retried(self):
        self.assertFalse(retry_decision("Compilation error", 30)[0])
        self.assertFalse(retry_decision(self.rate.replace("429", "404"), 30)[0])
        self.assertFalse(retry_decision(self.rate + "\nReceived status code 403", 30)[0])

    def test_fallback_and_success(self):
        calls, events, waits = [], [], []
        def run(args, origin):
            calls.append((args, origin))
            return (1, self.rate) if len(calls) == 1 else (0, "")
        result = execute(["help"], "primary", run, waits.append, events.append)
        self.assertEqual(result, (0, "alternate"))
        self.assertEqual(calls, [(["help"], "primary"), (["help"], "alternate")])
        self.assertEqual(waits, [30])
        self.assertEqual(len(events), 2)

    def test_bounded_attempts(self):
        calls, events, waits = [], [], []
        def run(args, origin):
            calls.append(origin)
            return 1, self.rate
        result = execute(["help"], "primary", run, waits.append, events.append)
        self.assertEqual(result[0], 1)
        self.assertEqual(calls, ["primary", "alternate", "primary", "alternate"])
        self.assertEqual(waits, list(DELAYS))
        self.assertFalse(events[-1]["retry"])

    def test_init_compile_error_not_retried(self):
        self.assertFalse(retry_decision(self.rate + "\nCould not compile initialization script", 30)[0])

    def test_cache_hit_no_network(self):
        events = []
        calls = []
        def run(args, origin):
            calls.append((args, origin))
            return 0, ""
        self.assertEqual(cache_first(["help"], "primary", run, events.append), (0, False))
        self.assertEqual(calls, [(["--offline", "help"], "primary")])
        self.assertEqual(events[0]["status"], "cache_hit")

    def test_explicit_cache_miss_permits_online(self):
        events = []
        miss = "No cached version of com.google.code.gson:gson:2.10.1 available for offline mode."
        self.assertEqual(cache_first(["help"], "primary", lambda a, o: (1, miss), events.append), (1, True))
        self.assertEqual(events[0]["status"], "cache_miss")

    def test_offline_integrity_failure_never_falls_back(self):
        events = []
        msg = "No cached resource available for offline mode. Dependency verification failed"
        self.assertEqual(cache_first(["help"], "primary", lambda a, o: (1, msg), events.append), (1, False))

    def test_offline_compile_failure_never_falls_back(self):
        events = []
        self.assertEqual(cache_first(["help"], "primary", lambda a, o: (1, "Compilation failed"), events.append), (1, False))

    def test_no_retry_on_build_failure(self):
        events, waits = [], []
        result = execute(["help"], "primary", lambda a, o: (1, "Compilation failed"),
                         waits.append, events.append)
        self.assertEqual(result, (1, "primary"))
        self.assertEqual(len(events), 1)
        self.assertFalse(waits)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    elif sys.argv[1:] == ["--smoke-test"]:
        smoke_test()
    else:
        raise SystemExit(main(sys.argv[1], sys.argv[2:]))
