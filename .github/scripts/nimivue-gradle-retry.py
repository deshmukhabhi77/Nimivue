#!/usr/bin/env python3
"""Classify only Gradle's reported dependency-fetch failure causes.

Unknown or mixed failures stop. Text outside "* What went wrong:" can never
authorize a retry. No repository, dependency version or Gradle option is changed.
"""
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
BOUNDARY = re.compile(r"^\* (?:Try|Exception is|Get more help)\b|^BUILD (?:FAILED|SUCCESSFUL)\b|^[=-]{5,}$")
RESOLUTION = re.compile(
    r"^Could not resolve (?:all (?:artifacts|files|dependencies|task dependencies) "
    r"for configuration .+|[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+:\S+)\.?$"
)
CONTEXT = re.compile(
    r"^(?:Execution failed for task '.+'\.|"
    r"Could not determine the dependencies of task '.+'\.|"
    r"A problem occurred configuring (?:root )?project '.+'\.|"
    r"Could not download .+|Could not parse POM https?://.+)$"
)
FETCH = re.compile(r"^Could not (?:(?:GET|HEAD)\b|get resource\b|download\b)")
URL = re.compile(r"https?://[^\s'\"()<>]+")
STATUS = re.compile(
    r"\b(?:HTTP(?:/[0-9.]+)?(?: Error| response code)?|"
    r"(?:Received )?status(?: code)?|response code)\s*:?\s*(\d{3})\b",
    re.IGNORECASE,
)
TRANSIENT = re.compile(
    r"\b(?:Too Many Requests|Read timed out|Connect timed out|Connection reset|"
    r"Connection timed out|Temporary failure in name resolution)\b",
    re.IGNORECASE,
)
NETWORK_LEAF = re.compile(
    r"^(?:(?:[A-Za-z_][\w$]*\.)+[A-Za-z_][\w$]*(?:Exception|Error):\s*)?"
    r"(?:Read timed out|Connect timed out|Connection reset|Connection timed out|"
    r"(?:[A-Za-z0-9.-]+:\s*)?Temporary failure in name resolution|"
    r"Connect to .+|(?:Received |Server returned )?(?:HTTP|status code|response code)\b.*|"
    r"Too Many Requests)[.!]?$",
    re.IGNORECASE,
)
PERMANENT = re.compile(
    r"\b(?:UnknownHostException|No such host|Name or service not known|No such repository|"
    r"repository .+ does not exist|Could not find (?:method|property|plugin)\b)",
    re.IGNORECASE,
)
FATAL = re.compile(
    r"\b(?:There were failing tests|Compilation error|Script compilation errors?|"
    r"Could not compile (?:build|settings) file|format violations|"
    r"A problem occurred evaluating|Could not get unknown property|Unresolved reference)\b",
    re.IGNORECASE,
)
COMPILER_DIAGNOSTIC = re.compile(
    r"^(?:e:\s|[^>\n]*\.(?:java|kt|kts):\d+(?::\d+)?:\s*error:)",
    re.MULTILINE,
)
GSON_PATH = re.compile(r"/com/google/code/gson/(?:gson|gson-parent)/[^/]+/[^/]+$")


def failure_blocks(text):
    blocks, active = [], None
    for line in text.splitlines():
        if line.strip() == "* What went wrong:":
            if active is not None:
                blocks.append(active)
            active = []
        elif active is not None:
            if BOUNDARY.match(line.strip()):
                blocks.append(active)
                active = None
            else:
                active.append(line)
    if active is not None:
        blocks.append(active)
    return blocks


def cause_tree(lines):
    root, stack, required_by = None, [], False
    for line in lines:
        if not line.strip():
            continue
        stripped = line.lstrip()
        if root is None:
            if stripped.startswith(">"):
                return None
            root = {"text": stripped, "children": [], "indent": -1}
            stack = [root]
            continue
        if not stripped.startswith(">"):
            if stripped == "Required by:":
                required_by = True
            elif not (required_by and line[0].isspace()):
                return None
            continue
        required_by = False
        indent = len(line) - len(stripped)
        node = {"text": stripped[1:].strip(), "children": [], "indent": indent}
        while stack and stack[-1]["indent"] >= indent:
            stack.pop()
        if not stack:
            return None
        stack[-1]["children"].append(node)
        stack.append(node)
    return root


def fetch_url(text):
    if not FETCH.match(text):
        return None
    urls = URL.findall(text)
    if len(urls) != 1:
        return None
    try:
        parsed = urlsplit(urls[0].rstrip("."))
        if parsed.scheme not in ("https", "http") or not parsed.hostname:
            return None
    except ValueError:
        return None
    return parsed


def transient(text):
    codes = [int(value) for value in STATUS.findall(text)]
    if codes:
        return all(code == 429 or 500 <= code <= 599 for code in codes)
    return bool(TRANSIENT.search(text))


def retry_fetches(node, ancestors=()):
    text = node["text"]
    if PERMANENT.search(text) or FATAL.search(text):
        return None
    codes = [int(value) for value in STATUS.findall(text)]
    if codes and not all(code == 429 or 500 <= code <= 599 for code in codes):
        return None
    path = (*ancestors, node)
    if node["children"]:
        if not (RESOLUTION.fullmatch(text) or CONTEXT.fullmatch(text) or fetch_url(text)):
            return None
        fetched = []
        for child in node["children"]:
            result = retry_fetches(child, path)
            if result is None:
                return None
            fetched.extend(result)
        return fetched
    if not transient(text) or not (fetch_url(text) or NETWORK_LEAF.fullmatch(text)):
        return None
    if not any(RESOLUTION.fullmatch(parent["text"]) for parent in path):
        return None
    # Use the closest actual failed fetch, not "Required by", earlier output,
    # a parent POM's coordinate, or an unrelated dependency's request.
    for parent in reversed(path):
        parsed = fetch_url(parent["text"])
        if parsed is not None:
            return [parsed]
    return None


def classify(text):
    text = ANSI.sub("", text)
    if COMPILER_DIAGNOSTIC.search(text):
        return "stop"
    blocks = failure_blocks(text)
    if not blocks:
        return "stop"
    fetched = []
    for block in blocks:
        tree = cause_tree(block)
        if tree is None:
            return "stop"
        result = retry_fetches(tree)
        if not result:
            return "stop"
        fetched.extend(result)
    return "retry-gson" if any(GSON_PATH.search(url.path) for url in fetched) else "retry"


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: nimivue-gradle-retry.py GRADLE_LOG")
    print(classify(Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")))


if __name__ == "__main__":
    main()
