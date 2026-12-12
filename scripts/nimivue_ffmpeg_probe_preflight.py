#!/usr/bin/env python3
"""Offline regression tests of the actual FFmpeg probe recipe and its guards."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

PROBE = pathlib.Path(__file__).with_name("nimivue_ffmpeg_716_probe.sh")
TEXT = PROBE.read_text(encoding="utf-8")


def block(start, end):
    if TEXT.count(start) != 1 or TEXT.count(end) != 1:
        raise ValueError("Missing or duplicated probe section")
    a = TEXT.index(start)
    b = TEXT.index(end, a + len(start))
    return TEXT[a:b]


def shell(source, *args, env=None):
    return subprocess.run(["bash", "-euo", "pipefail", "-c", source, "preflight", *map(str, args)],
                          text=True, capture_output=True, timeout=15, env=env)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def assert_pass(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_complete_bash_syntax(self):
        self.assert_pass(subprocess.run(["bash", "-n", str(PROBE)], text=True, capture_output=True))

    def test_no_duplicate_build_or_staging(self):
        for marker in ('./buildall.sh --arch arm64 "$target"',
                       '> "$out/RESULT.txt"',
                       '# Local staging for the isolated integration job;',
                       '> "$out/FFMPEG-LIBRARY-SHA256SUMS.txt"',
                       '> "$out/LIBXML2-APPLICABILITY.txt"'):
            with self.subTest(marker=marker):
                self.assertEqual(TEXT.count(marker), 1)
        self.assertLess(TEXT.index('> "$out/LIBXML2-APPLICABILITY.txt"'),
                        TEXT.index('# Local staging for the isolated integration job;'))

    def test_xml_pin_selection(self):
        fragment = block('xml_version=2.13.9\n', 'checkout_exact https://github.com/GNOME/libxml2.git')
        for mode, version, pin in (("0", "2.13.9", "04af2cabb9f859c198b8a553c028a87481199410"),
                                   ("1", "2.15.4", "96498992efa48d52b0e8b83058bd88dbdaf153c1")):
            with self.subTest(mode=mode):
                result = shell(fragment + 'printf "%s %s\\n" "$xml_version" "$xml_pin"',
                               env=dict(os.environ, NIMIVUE_LIBXML2_MODERN=mode))
                self.assert_pass(result)
                self.assertEqual(result.stdout.strip(), version + " " + pin)

    def recipe(self, original, version):
        from nimivue_ffmpeg_libxml2 import patch_recipe
        target = self.root / "scripts/libxml2.sh"
        target.parent.mkdir(exist_ok=True)
        target.write_text(original)
        patch_recipe(target, version)
        return target

    def original_recipe(self):
        from nimivue_ffmpeg_libxml2 import UPSTREAM_RECIPE_SHA256
        import hashlib
        content = PROBE.with_name("fixtures").joinpath("ffmpeg-libxml2-upstream.sh").read_bytes()
        self.assertEqual(hashlib.sha256(content).hexdigest(), UPSTREAM_RECIPE_SHA256)
        return content.decode()

    def recipe_environment(self):
        source = self.root / "deps/libxml2"
        source.mkdir(parents=True)
        include = self.root / "include"
        include.mkdir()
        (include / "path.sh").write_text('ndk_triple=aarch64-linux-android\ncores=2\nprefix_dir="prefix with spaces"\n')
        bindir = self.root / "bin"
        bindir.mkdir()
        # Reproduce autogen.sh's actual NOCONFIGURE contract. The old wrapper
        # fails here before it ever reaches its --without-iconv invocation.
        (source / "autogen.sh").write_text('''#!/bin/bash -e
printf 'bootstrap\\n' >> "$EVENTS"
cp configure.template configure
chmod +x configure
if [ -z "${NOCONFIGURE:-}" ]; then ./configure "$@"; fi
''')
        (source / "configure.template").write_text('''#!/bin/bash -e
printf 'configure\\n' >> "$EVENTS"
printf '%s\\n' "$@" > "$CONFIGURE_ARGS"
for arg in "$@"; do
    if [ "$arg" = "--without-iconv" ]; then found=1; fi
done
if [ "${found:-0}" != 1 ]; then
    echo 'configure: error: libiconv not found' >&2
    exit 1
fi
if [ "${FAIL_CONFIGURE:-0}" = 1 ]; then exit 77; fi
touch Makefile
''')
        (bindir / "make").write_text('''#!/bin/bash -e
test -f Makefile
printf 'make %s\\n' "$*" >> "$EVENTS"
if [ "${1:-}" = distclean ]; then rm Makefile; fi
''')
        (source / "autogen.sh").chmod(0o755)
        (bindir / "make").chmod(0o755)
        env = dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ["PATH"],
                   EVENTS=str(self.root / "events"), CONFIGURE_ARGS=str(self.root / "args"))
        return source, env

    def run_recipe(self, recipe, source, env, command="build"):
        return subprocess.run(["bash", "-e", str(recipe), command], cwd=source,
                              env=env, text=True, capture_output=True, timeout=15)

    def test_original_recipe_reproduces_build4_failure(self):
        source, env = self.recipe_environment()
        target = self.root / "upstream.sh"
        target.write_text(self.original_recipe())
        result = self.run_recipe(target, source, env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("libiconv not found", result.stderr)
        self.assertEqual((self.root / "events").read_text().splitlines(), ["bootstrap", "configure"])

    def test_first_and_repeated_build_use_one_complete_configure(self):
        source, env = self.recipe_environment()
        for version, flags in (("2.13.9", ["--with-xptr", "--without-xptr-locs"]),
                               ("2.15.4", ["--with-xptr"])):
            with self.subTest(version=version):
                # Each version starts from a clean source checkout.
                for name in ("configure", "Makefile"):
                    (source / name).unlink(missing_ok=True)
                (self.root / "events").write_text("")
                target = self.recipe(self.original_recipe(), version)
                self.assert_pass(self.run_recipe(target, source, env))
                self.assertEqual((self.root / "events").read_text().splitlines(),
                                 ["bootstrap", "configure", "make -j2", "make DESTDIR=prefix with spaces install"])
                self.assertEqual((self.root / "args").read_text().splitlines(),
                                 ["--host=aarch64-linux-android", "--without-python", "--without-iconv"] + flags)
                (self.root / "events").write_text("")
                self.assert_pass(self.run_recipe(target, source, env))
                self.assertEqual((self.root / "events").read_text().splitlines(),
                                 ["make distclean", "configure", "make -j2", "make DESTDIR=prefix with spaces install"])

    def test_clean_unconfigured_tree_does_not_bootstrap(self):
        source, env = self.recipe_environment()
        target = self.recipe(self.original_recipe(), "2.15.4")
        self.assert_pass(self.run_recipe(target, source, env, "clean"))
        self.assertFalse((self.root / "events").exists())
        self.assertNotEqual(self.run_recipe(target, source, env, "unknown").returncode, 0)
        self.assertFalse((self.root / "events").exists())

    def test_failed_configure_stops_before_make(self):
        source, env = self.recipe_environment()
        env["FAIL_CONFIGURE"] = "1"
        target = self.recipe(self.original_recipe(), "2.15.4")
        result = self.run_recipe(target, source, env)
        self.assertEqual(result.returncode, 77)
        self.assertEqual((self.root / "events").read_text().splitlines(), ["bootstrap", "configure"])

    def test_configure_context_mismatch_fails_closed(self):
        for original, version in ((self.original_recipe() + "\n", "2.15.4"),
                                  (self.original_recipe().replace("--without-iconv", "--with-iconv"), "2.15.4"),
                                  (self.original_recipe(), "unreviewed")):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    self.recipe(original, version)
                self.assertEqual((self.root / "scripts/libxml2.sh").read_text(), original)

    def test_dependency_version_edits(self):
        fragment = block("grep -Fxq 'v_ffmpeg=n7.1'", 'git -C "$wrapper" diff -- buildscripts/include/depinfo.sh > "$out/FFMPEG-VERSION.patch"')
        target = self.root / "include/depinfo.sh"
        target.parent.mkdir(exist_ok=True)
        original = 'v_ffmpeg=n7.1\nv_ci_ffmpeg=n7.1\nv_mbedtls=3.6.2\nv_libxml2=2.13.5\nv_keep=unchanged\n'
        for version in ("2.13.9", "2.15.4"):
            with self.subTest(version=version):
                target.write_text(original)
                result = shell('build="$1"; xml_version="$2"\n' + fragment, self.root, version)
                self.assert_pass(result)
                self.assertEqual(target.read_text(), 'v_ffmpeg=n7.1.6\nv_ci_ffmpeg=n7.1.6\nv_mbedtls=3.6.8\nv_libxml2=' + version + '\nv_keep=unchanged\n')

    def macros(self, version, contents):
        fragment = block("if grep -Eq '^#define LIBXML_XPTR_LOCS_ENABLED'", 'find "$prefix" -maxdepth 1')
        (self.root / "LIBXML2-COMPILED-MACROS.txt").write_text(contents)
        result = shell('out="$1"; xml_version="$2"; xml_pin=fixture\n' + fragment, self.root, version)
        return result

    def test_valid_xml_macro_guards(self):
        for version in ("2.13.9", "2.15.4"):
            with self.subTest(version=version):
                result = self.macros(version, '#define LIBXML_DOTTED_VERSION "' + version + '"\n#define LIBXML_XPTR_ENABLED\n')
                self.assert_pass(result)
                self.assertIn('libxml2 ' + version, (self.root / "LIBXML2-APPLICABILITY.txt").read_text())

    def test_xml_macro_guards_reject_wrong_configuration(self):
        valid = '#define LIBXML_DOTTED_VERSION "2.15.4"\n#define LIBXML_XPTR_ENABLED\n'
        cases = (("2.15.4", valid.replace("2.15.4", "2.15.3")),
                 ("2.15.4", valid.replace("#define LIBXML_XPTR_ENABLED\n", "")),
                 ("2.15.4", valid + '#define LIBXML_XPTR_LOCS_ENABLED\n'),
                 ("2.13.9", '#define LIBXML_XPTR_LOCS_ENABLED\n'))
        for version, content in cases:
            with self.subTest(version=version, content=content):
                self.assertNotEqual(self.macros(version, content).returncode, 0)

    def test_saf_versioned_export_guard(self):
        fragment = block('for symbol in av_get_saf_open', "grep -Fq '&ff_saf_protocol'")
        names = ('av_get_saf_open', 'av_get_saf_close', 'av_set_saf_open', 'av_set_saf_close')
        path = self.root / 'SAF-EXPORTS.txt'
        path.write_text(''.join(n + '@@LIBAVUTIL_59 T 0 0\n' for n in names))
        self.assert_pass(shell('out="$1"\n' + fragment, self.root))
        path.write_text(''.join(n + '@@LIBAVUTIL_59 T 0 0\n' for n in names[:-1]))
        self.assertNotEqual(shell('out="$1"\n' + fragment, self.root).returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
