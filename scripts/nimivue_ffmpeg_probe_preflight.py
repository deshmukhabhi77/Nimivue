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
        fragment = block('python3 - "$build/scripts/libxml2.sh" "$xml_version"',
                         'git -C "$wrapper" diff -- buildscripts/scripts/libxml2.sh')
        target = self.root / "scripts/libxml2.sh"
        target.parent.mkdir(exist_ok=True)
        target.write_text(original)
        result = shell('build="$1"; xml_version="$2"\n' + fragment, self.root, version)
        return result, target.read_text()

    def test_both_configure_recipes(self):
        original = './configure \\\n\t--without-python \\\n\t--without-iconv\nmake\n'
        for version, flag in (("2.13.9", "--without-xptr-locs"), ("2.15.4", "--with-xptr")):
            with self.subTest(version=version):
                result, content = self.recipe(original, version)
                self.assert_pass(result)
                self.assertEqual(content, original.replace('--without-iconv\n', '--without-iconv \\\n\t' + flag + '\n'))
                self.assert_pass(subprocess.run(["bash", "-n"], input=content, text=True, capture_output=True))

    def test_configure_context_mismatch_fails_closed(self):
        for original in ('./configure --without-iconv\n', '\t--without-iconv\n\t--without-iconv\n'):
            with self.subTest(original=original):
                result, content = self.recipe(original, "2.15.4")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(content, original)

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
