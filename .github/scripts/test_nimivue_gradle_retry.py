#!/usr/bin/env python3
"""Offline regression tests: real-shaped Gradle causes and mocked Bash invocations."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
CLASSIFY = runpy.run_path(str(HERE / "nimivue-gradle-retry.py"))["classify"]
EXPERIMENT_13_7_1 = (HERE / "fixtures" / "nimivue-gradle-13.7.1-buildsrc-429.log").read_text(encoding="utf-8")

# Exact failure block retained from Beta #18, job 151555332569, with timestamps removed.
BETA18 = "FAILURE: Build failed with an exception.\n\n* What went wrong:\nCould not resolve all artifacts for configuration 'classpath'.\n> Could not resolve com.google.code.gson:gson:2.10.1.\n  Required by:\n      unspecified:unspecified:unspecified > org.gradle.toolchains.foojay-resolver-convention:org.gradle.toolchains.foojay-resolver-convention.gradle.plugin:0.9.0 > org.gradle.toolchains:foojay-resolver:0.9.0\n   > Could not resolve com.google.code.gson:gson:2.10.1.\n      > Could not get resource 'https://plugins.gradle.org/m2/com/google/code/gson/gson/2.10.1/gson-2.10.1.pom'.\n         > Could not GET 'https://repo.maven.apache.org/maven2/com/google/code/gson/gson/2.10.1/gson-2.10.1.pom'. Received status code 429 from server: Too Many Requests\n   > Could not resolve com.google.code.gson:gson:2.10.1.\n      > Could not get resource 'https://repo.maven.apache.org/maven2/com/google/code/gson/gson/2.10.1/gson-2.10.1.pom'.\n         > Could not GET 'https://repo.maven.apache.org/maven2/com/google/code/gson/gson/2.10.1/gson-2.10.1.pom'. Received status code 429 from server: Too Many Requests\n\n* Try:\n> Run with --info or --debug option to get more log output.\n"

GSON_URL = "https://repo.maven.apache.org/maven2/com/google/code/gson/gson/2.10.1/gson-2.10.1.pom"
KOTLIN_URL = "https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-stdlib/2.0.21/kotlin-stdlib-2.0.21.pom"
OTHER_URL = "https://dl.google.com/dl/android/maven2/com/squareup/okhttp3/okhttp/4.12.0/okhttp-4.12.0.pom"


def failure(cause):
    return "FAILURE: Build failed with an exception.\n\n* What went wrong:\n" + cause + "\n\n* Try:\n> Run with --info.\n"


def resolution(url=OTHER_URL, code=503, module="com.squareup.okhttp3:okhttp:4.12.0"):
    return failure(
        "Could not resolve all artifacts for configuration 'classpath'.\n"
        "> Could not resolve " + module + ".\n"
        "   > Could not get resource '" + url + "'.\n"
        "      > Could not GET '" + url + "'. Received status code " + str(code) + " from server: response"
    )


TEST_FAILURE = failure(
    "Execution failed for task ':app:testReleaseUnitTest'.\n"
    "> There were failing tests. SocketTimeoutException: Read timed out"
)
COMPILER_FAILURE = failure(
    "Execution failed for task ':app:compileReleaseKotlin'.\n"
    "> A failure occurred while executing org.jetbrains.kotlin.compilerRunner.GradleKotlinCompilerWorkAction\n"
    "   > Compilation error. See log for more details. Too Many Requests"
)
MIXED_FAILURE = failure(
    "Execution failed for task ':app:compileReleaseKotlin'.\n"
    "> Could not resolve all files for configuration ':app:releaseCompileClasspath'.\n"
    "   > Could not resolve com.google.code.gson:gson:2.10.1.\n"
    "      > Could not GET '" + GSON_URL + "'. Received status code 429 from server: Too Many Requests\n"
    "> Compilation error. See log for more details."
)
NO_REPOSITORY = failure(
    "Could not resolve all artifacts for configuration 'classpath'.\n"
    "> Could not resolve example:absent:1.0.\n"
    "   > Could not GET 'https://no-such-repository.invalid/example/absent/1.0/absent-1.0.pom'.\n"
    "      > java.net.UnknownHostException: no-such-repository.invalid"
)
UNRELATED_GSON = "Previously resolved com.google.code.gson:gson:2.10.1\n" + resolution()


# Exact Beta #24 buildSrc failure cause, after Gson recovery (job 152332564515).
BETA24 = "FAILURE: Build failed with an exception.\n\n* What went wrong:\nA problem occurred configuring project ':buildSrc'.\n> Could not resolve all artifacts for configuration 'classpath'.\n   > Could not resolve org.jetbrains.kotlin:kotlin-stdlib:2.0.21.\n     Required by:\n         project :buildSrc\n      > Could not resolve org.jetbrains.kotlin:kotlin-stdlib:2.0.21.\n         > Could not get resource 'https://plugins.gradle.org/m2/org/jetbrains/kotlin/kotlin-stdlib/2.0.21/kotlin-stdlib-2.0.21.pom'.\n            > Could not GET 'https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-stdlib/2.0.21/kotlin-stdlib-2.0.21.pom'. Received status code 429 from server: Too Many Requests\n   > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugin:2.0.21.\n     Required by:\n         project :buildSrc > org.gradle.kotlin.kotlin-dsl:org.gradle.kotlin.kotlin-dsl.gradle.plugin:5.2.0 > org.gradle.kotlin:gradle-kotlin-dsl-plugins:5.2.0\n      > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugin:2.0.21.\n         > Could not parse POM https://plugins.gradle.org/m2/org/jetbrains/kotlin/kotlin-gradle-plugin/2.0.21/kotlin-gradle-plugin-2.0.21.pom\n            > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugins-bom:2.0.21.\n               > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugins-bom:2.0.21.\n                  > Could not get resource 'https://plugins.gradle.org/m2/org/jetbrains/kotlin/kotlin-gradle-plugins-bom/2.0.21/kotlin-gradle-plugins-bom-2.0.21.pom'.\n                     > Could not GET 'https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-gradle-plugins-bom/2.0.21/kotlin-gradle-plugins-bom-2.0.21.pom'. Received status code 429 from server: Too Many Requests\n   > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugin-api:2.0.21.\n     Required by:\n         project :buildSrc > org.gradle.kotlin.kotlin-dsl:org.gradle.kotlin.kotlin-dsl.gradle.plugin:5.2.0 > org.gradle.kotlin:gradle-kotlin-dsl-plugins:5.2.0\n      > Could not resolve org.jetbrains.kotlin:kotlin-gradle-plugin-api:2.0.21.\n         > Could not get resource 'https://plugins.gradle.org/m2/org/jetbrains/kotlin/kotlin-gradle-plugin-api/2.0.21/kotlin-gradle-plugin-api-2.0.21.pom'.\n            > Could not GET 'https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-gradle-plugin-api/2.0.21/kotlin-gradle-plugin-api-2.0.21.pom'. Received status code 429 from server: Too Many Requests\n> There are 3 more failures with identical causes.\n\n* Try:\n> Run with --info.\n"


class ClassificationTests(unittest.TestCase):
    def test_experiment_13_7_1_rates_are_retryable_with_singular_summary(self):
        self.assertEqual(CLASSIFY(EXPERIMENT_13_7_1), "retry-central")
        self.assertEqual(CLASSIFY(EXPERIMENT_13_7_1.replace("an identical cause", "an unknown cause")), "stop")
        self.assertEqual(CLASSIFY(EXPERIMENT_13_7_1.replace("status code 429", "status code 404", 1)), "stop")

    def test_buildsrc_modules_select_mirror_individually(self):
        for group, name, version in (
            ("org.jetbrains", "annotations", "13.0"),
            ("org.sonatype.oss", "oss-parent", "7"),
            ("org.jetbrains.kotlinx", "kotlinx-coroutines-bom", "1.6.4"),
            ("org.jetbrains.kotlinx", "kotlinx-coroutines-core-jvm", "1.6.4"),
            ("org.jetbrains.intellij.deps", "trove4j", "1.0.20200330"),
            ("com.diffplug.spotless", "spotless-lib", "3.0.2"),
            ("com.diffplug.spotless", "spotless-lib-extra", "3.0.2"),
            ("com.squareup", "javawriter", "2.5.0"),
            ("org.ow2.asm", "asm", "9.7"),
            ("org.ow2", "ow2", "1.5.1"),
        ):
            with self.subTest(module=name):
                group_path = group.replace(".", "/")
                url = f"https://repo.maven.apache.org/maven2/{group_path}/{name}/{version}/{name}-{version}.pom"
                failure_log = resolution(url=url, code=429, module=f"{group}:{name}:{version}")
                self.assertEqual(CLASSIFY(failure_log), "retry-central")
                self.assertEqual(CLASSIFY(failure_log.replace(name, "unlisted-module")), "retry-central")

    def test_actual_beta24_buildsrc_kotlin_rate_limit(self):
        self.assertEqual(CLASSIFY(BETA24), "retry-central")
        self.assertEqual(CLASSIFY(BETA24.replace("identical causes.", "different causes.")), "stop")
        self.assertEqual(CLASSIFY(BETA24 + TEST_FAILURE), "stop")

    def test_mirror_selection_requires_exact_trusted_central_host_and_group(self):
        for host in ("repo.maven.apache.org", "repo1.maven.org", "maven-central.storage-download.googleapis.com"):
            url = KOTLIN_URL.replace("repo.maven.apache.org", host)
            self.assertEqual(CLASSIFY(resolution(url=url, code=429, module="org.jetbrains.kotlin:kotlin-stdlib:2.0.21")), "retry-central")
        for url in (
            KOTLIN_URL.replace("repo.maven.apache.org", "repo.maven.apache.org.invalid"),
            KOTLIN_URL.replace("repo.maven.apache.org", "repo.maven.apache.org:8443"),
            KOTLIN_URL.replace("https:", "http:"),
            KOTLIN_URL.replace("/maven2/", "/other/"),
            KOTLIN_URL.replace("/org/jetbrains/", "/org/../"),
        ):
            self.assertEqual(CLASSIFY(resolution(url=url, code=429)), "retry")

    def test_previously_unlisted_central_module_rotates(self):
        url = "https://repo.maven.apache.org/maven2/com/squareup/okhttp3/okhttp/4.12.0/okhttp-4.12.0.pom"
        self.assertEqual(CLASSIFY(resolution(url=url, code=429)), "retry-central")
        self.assertEqual(CLASSIFY(resolution(url=url, code=404)), "stop")

    def test_summary_cannot_authorize_retry_by_itself(self):
        self.assertEqual(CLASSIFY(failure("Could not resolve all artifacts for configuration 'classpath'.\n"
                                         "> There are 3 more failures with identical causes.")), "stop")
        self.assertEqual(CLASSIFY(BETA24 + COMPILER_FAILURE), "stop")

    def test_actual_beta18_rate_limit_rotates_gson(self):
        self.assertEqual(CLASSIFY(BETA18), "retry-central")

    def test_unrelated_gson_never_selects_the_mirror(self):
        self.assertEqual(CLASSIFY(UNRELATED_GSON), "retry")
        caused_by_gson = resolution().replace(
            "> Could not resolve com.squareup.okhttp3:okhttp:4.12.0.",
            "> Could not resolve com.squareup.okhttp3:okhttp:4.12.0.\n"
            "  Required by:\n      com.google.code.gson:gson:2.10.1",
        )
        self.assertEqual(CLASSIFY(caused_by_gson), "retry")
        parent_pom = failure(
            "Could not resolve all artifacts for configuration 'classpath'.\n"
            "> Could not resolve com.google.code.gson:gson:2.10.1.\n"
            "   > Could not parse POM " + GSON_URL + "\n"
            "      > Could not GET '" + OTHER_URL + "'. Received status code 503 from server: unavailable"
        )
        self.assertEqual(CLASSIFY(parent_pom), "retry")

    def test_non_gson_transient_fetch_retries_without_mirror(self):
        for code in (429, 500, 502, 503, 599):
            with self.subTest(code=code):
                self.assertEqual(CLASSIFY(resolution(code=code)), "retry")

    def test_http_permanent_failures_stop_even_with_timeout_noise(self):
        for code in (400, 401, 403, 404, 410):
            with self.subTest(code=code):
                self.assertEqual(CLASSIFY("Read timed out\n" + resolution(code=code)), "stop")
        self.assertEqual(CLASSIFY(resolution(code=401).replace("response", "Too Many Requests")), "stop")
        self.assertEqual(CLASSIFY(NO_REPOSITORY), "stop")
        self.assertEqual(CLASSIFY(failure("Could not find example:absent:1.0.\n> No such repository")), "stop")

    def test_real_test_compile_format_and_script_failures_stop(self):
        fixtures = [
            TEST_FAILURE, COMPILER_FAILURE, MIXED_FAILURE,
            failure("Execution failed for task ':spotlessKotlinCheck'.\n"
                    "> The following files had format violations: Read timed out"),
            failure("A problem occurred evaluating root project 'Aniyomi'.\n"
                    "> Could not find method bogus() for arguments [HTTP 429]"),
            "e: file:///src/App.kt:1:1 Unresolved reference: missing\n" + BETA18,
        ]
        for fixture in fixtures:
            with self.subTest(fixture=fixture):
                self.assertEqual(CLASSIFY(fixture), "stop")

    def test_every_failure_block_must_be_retryable(self):
        self.assertEqual(CLASSIFY(BETA18 + resolution()), "retry-central")
        self.assertEqual(CLASSIFY(BETA18 + TEST_FAILURE), "stop")
        self.assertEqual(CLASSIFY(BETA18 + resolution(code=404)), "stop")

    def test_stacktrace_or_unstructured_network_text_cannot_authorize_retry(self):
        self.assertEqual(CLASSIFY("Read timed out\nHTTP 429\n" + GSON_URL), "stop")
        permanent = failure("Task 'absent' not found in root project 'Aniyomi'.")
        self.assertEqual(CLASSIFY(permanent + "* Exception is:\n" + BETA18.split("* What went wrong:\n")[1]), "stop")
        self.assertEqual(CLASSIFY(failure("Could not resolve example:artifact:1.0.\n> Read timed out")), "stop")
        self.assertEqual(CLASSIFY("* What went wrong:\n\n* Try:\n"), "stop")

    def test_timeout_requires_an_actual_dependency_fetch(self):
        fixture = failure(
            "Could not resolve all files for configuration ':app:releaseCompileClasspath'.\n"
            "> Could not resolve com.squareup.okhttp3:okhttp:4.12.0.\n"
            "   > Could not GET '" + OTHER_URL + "'.\n"
            "      > java.net.SocketTimeoutException: Read timed out"
        )
        self.assertEqual(CLASSIFY(fixture), "retry")
        for cause in ("Connection reset", "Connection timed out", "Connect timed out",
                      "repo.maven.apache.org: Temporary failure in name resolution"):
            with self.subTest(cause=cause):
                self.assertEqual(CLASSIFY(fixture.replace("java.net.SocketTimeoutException: Read timed out", cause)), "retry")

    def test_unknown_or_mixed_causes_fail_closed(self):
        unknown = failure("Execution failed for task ':custom'.\n> Unknown failure: HTTP 429")
        self.assertEqual(CLASSIFY(unknown), "stop")
        self.assertEqual(CLASSIFY(BETA18.replace("Could not GET", "Unexpected fetch failure")), "stop")
        self.assertEqual(CLASSIFY(BETA18.replace("Received status code 429", "Received status code 404")), "stop")
        self.assertEqual(CLASSIFY(BETA18.replace("Could not get resource", "Could not run script for resource")), "stop")

    def test_gson_parent_and_ansi_output(self):
        parent = resolution(
            url=GSON_URL.replace("/gson/2.10.1/gson-", "/gson-parent/2.10.1/gson-parent-"),
            code=429, module="com.google.code.gson:gson-parent:2.10.1",
        )
        self.assertEqual(CLASSIFY(parent), "retry-central")
        self.assertEqual(CLASSIFY("\x1b[31m" + BETA18 + "\x1b[0m"), "retry-central")


GRADLE_STUB = r'''import json, os, pathlib, sys
root = pathlib.Path(os.environ["NIMIVUE_RETRY_TEST_ROOT"])
calls_file = root / "calls.json"
calls = json.loads(calls_file.read_text()) if calls_file.exists() else []
fixtures = json.loads((root / "attempts.json").read_text())
fixture = fixtures[min(len(calls), len(fixtures) - 1)]
calls.append({"argv": sys.argv[1:], "mirror": os.environ.get("NIMIVUE_CENTRAL_MIRROR", "")})
calls_file.write_text(json.dumps(calls))
print(fixture["log"], end="")
raise SystemExit(fixture["status"])
'''
SLEEP_STUB = r'''import json, os, pathlib, sys
path = pathlib.Path(os.environ["NIMIVUE_RETRY_TEST_ROOT"]) / "sleeps.json"
values = json.loads(path.read_text()) if path.exists() else []
values.append(sys.argv[1:])
path.write_text(json.dumps(values))
'''
TEE_STUB = r'''import os, pathlib, sys
data = sys.stdin.buffer.read()
pathlib.Path(sys.argv[1]).write_bytes(data)
sys.stdout.buffer.write(data)
raise SystemExit(int(os.environ["NIMIVUE_RETRY_TEE_STATUS"]))
'''


class ShellTests(unittest.TestCase):
    def invoke(self, attempts, initial_mirror=None, missing_helper=False, tee_status=None):
        with tempfile.TemporaryDirectory(prefix="nimivue-retry-test-") as directory:
            root = Path(directory)
            scripts = root / ".github/scripts"
            scripts.mkdir(parents=True)
            for filename in ("nimivue-gradle.sh", "nimivue-gradle-retry.py"):
                shutil.copyfile(HERE / filename, scripts / filename)
            if missing_helper:
                (scripts / "nimivue-gradle-retry.py").unlink()
            (root / "attempts.json").write_text(json.dumps(
                [{"status": status, "log": log} for status, log in attempts]
            ))
            bindir = root / "bin"
            bindir.mkdir()
            for path, body in ((root / "gradlew", GRADLE_STUB), (bindir / "sleep", SLEEP_STUB)):
                path.write_text("#!" + sys.executable + "\n" + body)
                path.chmod(0o755)
            if tee_status is not None:
                path = bindir / "tee"
                path.write_text("#!" + sys.executable + "\n" + TEE_STUB)
                path.chmod(0o755)
            env = dict(os.environ)
            env.pop("NIMIVUE_CENTRAL_MIRROR", None)
            if initial_mirror is not None:
                env["NIMIVUE_CENTRAL_MIRROR"] = initial_mirror
            env.update(
                PATH=str(bindir) + os.pathsep + env.get("PATH", ""),
                RUNNER_TEMP=str(root), GITHUB_ENV=str(root / "github-env"),
                NIMIVUE_RETRY_TEST_ROOT=str(root),
                NIMIVUE_RETRY_TEE_STATUS=str(tee_status or 0),
            )
            args = ["spotlessCheck", ":app:testReleaseUnitTest", "-Pfixture=one two", "--no-daemon", "--stacktrace"]
            result = subprocess.run(
                ["bash", str(scripts / "nimivue-gradle.sh"), *args],
                cwd=root, env=env, text=True, capture_output=True, timeout=20,
            )
            def read_json(name):
                path = root / name
                return json.loads(path.read_text()) if path.exists() else []
            calls, sleeps = read_json("calls.json"), read_json("sleeps.json")
            env_file = root / "github-env"
            published = env_file.read_text() if env_file.exists() else ""
            self.assertEqual(list(root.glob("nimivue-gradle.*")), [], "Temporary log was not cleaned")
            for call in calls:
                self.assertEqual(call["argv"], ["--no-build-cache", "--no-parallel", "--max-workers=2", *args])
            return result, calls, sleeps, published

    def test_success_preserves_invocation_and_publishes_current_mirror(self):
        result, calls, sleeps, published = self.invoke([(0, "BUILD SUCCESSFUL\n")])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 1)
        self.assertEqual(sleeps, [])
        self.assertEqual(published, "NIMIVUE_CENTRAL_MIRROR=\n")

    def test_two_rate_limits_rotate_gson_with_existing_delays(self):
        result, calls, sleeps, published = self.invoke([(9, BETA18), (10, BETA18), (0, "BUILD SUCCESSFUL\n")])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call["mirror"] for call in calls], ["", "google", "repo1"])
        self.assertEqual(sleeps, [["60"], ["120"]])
        self.assertEqual(published, "NIMIVUE_CENTRAL_MIRROR=repo1\n")

    def test_beta24_gson_then_kotlin_rotates_both_groups(self):
        result, calls, sleeps, published = self.invoke([(9, BETA18), (10, BETA24), (0, "BUILD SUCCESSFUL\n")])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call["mirror"] for call in calls], ["", "google", "repo1"])
        self.assertEqual(sleeps, [["60"], ["120"]])
        self.assertEqual(published, "NIMIVUE_CENTRAL_MIRROR=repo1\n")

    def test_experiment_13_7_1_can_reach_third_attempt(self):
        result, calls, sleeps, published = self.invoke(
            [(9, BETA18), (10, EXPERIMENT_13_7_1), (0, "BUILD SUCCESSFUL\n")]
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([call["mirror"] for call in calls], ["", "google", "repo1"])
        self.assertEqual(sleeps, [["60"], ["120"]])
        self.assertEqual(published, "NIMIVUE_CENTRAL_MIRROR=repo1\n")

    def test_three_attempt_ceiling_preserves_last_gradle_status(self):
        result, calls, sleeps, published = self.invoke([(7, BETA18), (11, BETA18), (42, BETA18), (0, "must not run\n")])
        self.assertEqual(result.returncode, 42, result.stdout + result.stderr)
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [["60"], ["120"]])
        self.assertEqual(published, "")

    def test_non_gson_retry_does_not_switch_mirror(self):
        for log in (resolution(), UNRELATED_GSON):
            with self.subTest(log=log):
                result, calls, sleeps, published = self.invoke([(6, log), (0, "BUILD SUCCESSFUL\n")])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([call["mirror"] for call in calls], ["", ""])
                self.assertEqual(sleeps, [["60"]])
                self.assertEqual(published, "NIMIVUE_CENTRAL_MIRROR=\n")

    def test_non_retryable_failures_keep_original_status_and_run_once(self):
        for log in (TEST_FAILURE, COMPILER_FAILURE, MIXED_FAILURE, NO_REPOSITORY,
                    resolution(code=401), resolution(code=404)):
            with self.subTest(log=log):
                result, calls, sleeps, published = self.invoke([(23, log), (0, "must not run\n")])
                self.assertEqual(result.returncode, 23, result.stdout + result.stderr)
                self.assertEqual(len(calls), 1)
                self.assertEqual(sleeps, [])
                self.assertEqual(published, "")

    def test_existing_mirror_cycles_without_new_endpoint(self):
        result, calls, sleeps, published = self.invoke(
            [(1, BETA18), (1, BETA18), (0, "BUILD SUCCESSFUL\n")], initial_mirror="google"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call["mirror"] for call in calls], ["google", "repo1", "canonical"])
        self.assertEqual(sleeps, [["60"], ["120"]])
        self.assertEqual(published, "NIMIVUE_CENTRAL_MIRROR=canonical\n")

    def test_classifier_failure_keeps_gradle_failure(self):
        result, calls, sleeps, published = self.invoke([(31, BETA18)], missing_helper=True)
        self.assertEqual(result.returncode, 31, result.stdout + result.stderr)
        self.assertEqual(len(calls), 1)
        self.assertEqual(sleeps, [])
        self.assertEqual(published, "")

    def test_logging_failure_cannot_mask_gradle_failure_or_retry(self):
        for gradle_status, expected in ((17, 17), (0, 33)):
            with self.subTest(gradle_status=gradle_status):
                result, calls, sleeps, published = self.invoke(
                    [(gradle_status, BETA18)], tee_status=33
                )
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                self.assertEqual(len(calls), 1)
                self.assertEqual(sleeps, [])
                self.assertEqual(published, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
