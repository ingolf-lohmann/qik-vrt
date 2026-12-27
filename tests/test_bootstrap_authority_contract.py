# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Offline CLI-contract regression: no install, network, or service mutation."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(os.environ.get('QIKVRT_TEST_BOOTSTRAP', ROOT / 'tools/bootstrap-runtime.sh'))


class BootstrapFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'tools').mkdir()
        self.script = self.root / 'tools/bootstrap-runtime.sh'
        shutil.copyfile(SCRIPT, self.script)
        helper = ROOT / 'tools/qikvrt_bootstrap_recovery_readback.py'
        if helper.exists():
            shutil.copyfile(helper, self.root / 'tools' / helper.name)
        (self.root / 'runtime/toolchains').mkdir(parents=True)
        shutil.copyfile(ROOT / 'runtime/toolchains/requirements-xml2rfc-3.34.0.txt',
                        self.root / 'runtime/toolchains/requirements-xml2rfc-3.34.0.txt')
        # Stub only the existing GH entry point, recording its argv. No real
        # installer can be reached: exit 1 deliberately for --install.
        (self.root / 'tools/bootstrap-gh.sh').write_text(
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$QIKVRT_TEST_GH_ARGS"\n'
            'case "$1" in --check-only) exit 20;; --install) exit 1;; *) exit 2;; esac\n')
        self.log = self.root / 'gh-args'
        self.env = dict(os.environ, QIKVRT_TOOLCHAIN_CACHE=str(self.root / 'cache'),
                        QIKVRT_TEST_GH_ARGS=str(self.log))
        # Deterministic prerequisites, only these two command probes are mocked.
        bindir = self.root / 'bin'
        bindir.mkdir()
        for name, script in {'node': '#!/bin/sh\necho v24.0.0\n',
                             'python3.12': '#!/bin/sh\nexit 0\n'}.items():
            path = bindir / name
            path.write_text(script)
            path.chmod(0o755)
        self.env['PATH'] = str(bindir) + os.pathsep + os.environ['PATH']

    def run_cli(self, *args):
        return subprocess.run(['sh', str(self.script), *args], env=self.env,
                              capture_output=True, text=True, timeout=15)

class BootstrapContract(BootstrapFixture):
    def test_all_and_ietf_checks_reach_the_unchanged_gh_contract(self):
        for profile in ('all', 'ietf'):
            with self.subTest(profile=profile):
                result = self.run_cli('--check-only', '--profile', profile)
                self.assertEqual(result.returncode, 20, result.stdout + result.stderr)
                self.assertEqual(self.log.read_text().splitlines(),
                                 ['--check-only', '--cache-dir', str(self.root / 'cache')])
                self.assertIn('fresh hash-locked derivation', result.stderr)

    def test_install_requires_consent_and_dispatches_existing_installer(self):
        denied = self.run_cli('--install', '--profile', 'ietf')
        self.assertEqual(denied.returncode, 1)
        self.assertIn('--install requires --accept-third-party', denied.stderr)
        self.assertFalse(self.log.exists())
        accepted = self.run_cli('--install', '--accept-third-party', '--profile', 'ietf')
        self.assertEqual(accepted.returncode, 1)  # deliberate stub, no real install
        self.assertEqual(self.log.read_text().splitlines(),
                         ['--install', '--accept-third-party', '--cache-dir', str(self.root / 'cache')])

    def test_existing_profiles_cannot_disable_github(self):
        for profile in ('core', 'ietf', 'formal', 'audio', 'publication', 'all'):
            with self.subTest(profile=profile):
                result = self.run_cli('--check-only', '--profile', profile, '--adapter', 'none')
                self.assertEqual(result.returncode, 1)
                self.assertIn('existing profiles require the GitHub adapter', result.stderr)
        self.assertFalse(self.log.exists())

    def test_standalone_none_does_not_invoke_github(self):
        result = self.run_cli('--check-only', '--profile', 'self-host', '--adapter', 'none')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.log.exists())


class AddedBootstrapContract(BootstrapFixture):
    # The legacy test group itself is run once independently, including against
    # the original/site negative control. New tests require the candidate.
    def test_json_is_opt_in_and_does_not_claim_execution(self):
        plain = self.run_cli('--check-only', '--profile', 'self-host', '--adapter', 'none')
        self.assertIn('PASS: self-host Node', plain.stdout)
        result = self.run_cli('--check-only', '--profile', 'self-host', '--adapter', 'none', '--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['state'], 'PREREQUISITES_ONLY')
        self.assertEqual(data['next_operation'], 'verify')
        self.assertFalse(data['execution_verified'])
        self.assertFalse(data['effect_ack_done'])
        self.assertIn('PASS: self-host Node', result.stderr)

    def test_json_reports_continue(self):
        (self.root / 'bin/node').write_text('#!/bin/sh\necho v20.0.0\n')
        result = self.run_cli('--check-only', '--profile', 'self-host', '--json')
        data = json.loads(result.stdout)
        self.assertEqual((result.returncode, data['exit_code'], data['state']), (20, 20, 'CONTINUE'))
        self.assertIsNone(data['next_operation'])

    def test_json_rejects_install_and_recovery_cannot_override_check(self):
        cases = [('--install', '--accept-third-party', '--profile', 'self-host', '--json'),
                 ('--check-only', '--recovery-readback', '--profile', 'self-host-systemd', '--json'),
                 ('--recovery-readback', '--profile', 'self-host-systemd'),
                 ('--recovery-readback', '--profile', 'self-host', '--json'),
                 ('--install', '--check-only', '--recovery-readback', '--profile', 'self-host-systemd', '--json')]
        for args in cases:
            with self.subTest(args=args):
                self.assertEqual(self.run_cli(*args).returncode, 2)
        self.assertFalse(self.log.exists())

    def test_recovery_precheck_block_reports_exactly_one_json(self):
        target = self.root / 'real-cache'
        target.mkdir()
        (self.root / 'cache').symlink_to(target, target_is_directory=True)
        result = self.run_cli('--recovery-readback', '--profile', 'self-host-systemd', '--adapter', 'none', '--json')
        data = json.loads(result.stdout)
        self.assertEqual((result.returncode, data['exit_code'], data['state']), (1, 1, 'BLOCK'))
        self.assertEqual(data['package'], 'BLOCK_PREREQUISITES')
        self.assertEqual(data['ssh']['state'], 'NOT_ATTEMPTED')
        self.assertEqual(data['systemd']['state'], 'NOT_ATTEMPTED')
        self.assertFalse(data['automatic_retry'])
        self.assertFalse(data['writer_admitted'])
        self.assertFalse(data['execution_verified'])
        self.assertFalse(data['effect_ack_done'])
        self.assertIn('cache path contains a symlink', result.stderr)
        self.assertFalse(self.log.exists())

    def test_recovery_helper_result_has_no_second_exit_record(self):
        import shlex
        import sys
        # Use the actual helper; only the 3.12 version probe is stubbed.
        python = self.root / 'bin/python3.12'
        python.write_text('#!/bin/sh\ncase "$1" in -c) exit 0;; esac\nexec '
                          + shlex.quote(sys.executable) + ' "$@"\n')
        for name in ('QIKVRT_S1_MANIFEST_SHA256', 'QIKVRT_S1_SOURCE_HEAD', 'QIKVRT_S1_SOURCE_TREE'):
            self.env.pop(name, None)
        result = self.run_cli('--recovery-readback', '--profile', 'self-host-systemd', '--adapter', 'none', '--json')
        data = json.loads(result.stdout)
        self.assertEqual((result.returncode, data['exit_code'], data['state']), (20, 20, 'HOLD'))
        self.assertEqual(data['package'], 'HOLD_INDEPENDENT_RELEASE_BINDING_REQUIRED')
        self.assertFalse(data['execution_verified'])
        self.assertFalse(data['effect_ack_done'])
        self.assertFalse(self.log.exists())

    def test_systemd_prerequisite_check_does_not_accept_container_pid1(self):
        pid1 = Path('/proc/1/comm')
        if not pid1.exists() or pid1.read_text().strip() == 'systemd':
            self.skipTest('negative PID1 environment unavailable')
        result = self.run_cli('--check-only', '--profile', 'self-host-systemd', '--json')
        data = json.loads(result.stdout)
        self.assertNotEqual(data['exit_code'], 0)
        self.assertFalse(data['execution_verified'])


class RecoveryReadbackContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.marker = self.root / 'UNSAFE_IMPORT'
        self.package = self.root / 'package'
        (self.package / 'tools').mkdir(parents=True)
        self.launcher = self.package / 'tools/qikvrt_self_host.py'
        self.launcher.write_text('from pathlib import Path\nPath(' + repr(str(self.marker)) + ').touch()\n')
        self.head, self.tree = 'a' * 40, 'b' * 40
        self.manifest = self.package / 'MANIFEST.json'
        self.manifest.write_text(json.dumps({
            'schema': 'qikvrt-self-host-package/v1', 'effect_ack_done': False,
            'source_head': self.head, 'source_tree': self.tree,
            'files': {'tools/qikvrt_self_host.py': {'bytes': self.launcher.stat().st_size,
                'sha256': hashlib.sha256(self.launcher.read_bytes()).hexdigest(), 'mode': '100644'}}
        }))
        self.pin = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        self.env = dict(os.environ, QIKVRT_S1_PACKAGE_PATH=str(self.package),
                        QIKVRT_S1_MANIFEST_SHA256=self.pin, QIKVRT_S1_SOURCE_HEAD=self.head,
                        QIKVRT_S1_SOURCE_TREE=self.tree)
        self.helper = ROOT / 'tools/qikvrt_bootstrap_recovery_readback.py'

    def check_hold(self, expected, **changes):
        env = dict(self.env)
        env.update(changes)
        result = subprocess.run([os.environ.get('PYTHON', 'python3'), '-I', '-B', '-S', str(self.helper), '20'],
                                capture_output=True, text=True, env=env, timeout=10)
        data = json.loads(result.stdout)
        self.assertEqual((result.returncode, data['state'], data['package']), (20, 'HOLD', expected))
        self.assertEqual(data['ssh']['state'], 'NOT_ATTEMPTED')
        self.assertFalse(data['writer_admitted'])
        self.assertFalse(data['execution_verified'])
        self.assertFalse(data['effect_ack_done'])
        self.assertFalse(self.marker.exists(), 'unverified launcher imported')

    def test_missing_independent_pin(self):
        self.check_hold('HOLD_INDEPENDENT_RELEASE_BINDING_REQUIRED', QIKVRT_S1_MANIFEST_SHA256='')

    def test_wrong_pin(self):
        self.check_hold('HOLD_PACKAGE_OR_RUNTIME_MISMATCH', QIKVRT_S1_MANIFEST_SHA256='c' * 64)

    def test_wrong_source_head(self):
        self.check_hold('HOLD_PACKAGE_OR_RUNTIME_MISMATCH', QIKVRT_S1_SOURCE_HEAD='c' * 40)

    def test_wrong_source_tree(self):
        self.check_hold('HOLD_PACKAGE_OR_RUNTIME_MISMATCH', QIKVRT_S1_SOURCE_TREE='c' * 40)

    def test_modified_launcher(self):
        self.launcher.write_text(self.launcher.read_text() + '# altered\n')
        self.check_hold('HOLD_PACKAGE_OR_RUNTIME_MISMATCH')

    def test_symlink_launcher(self):
        target = self.root / 'outside.py'
        self.launcher.rename(target)
        self.launcher.symlink_to(target)
        self.check_hold('HOLD_PACKAGE_OR_RUNTIME_MISMATCH')

    def test_unmanifested_file(self):
        (self.package / 'unexpected.py').write_text('pass\n')
        self.check_hold('HOLD_PACKAGE_OR_RUNTIME_MISMATCH')

    def test_provider_without_original_recovery_method_holds(self):
        import sys
        import types
        spec = importlib.util.spec_from_file_location('recovery_candidate', self.helper)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        provider = types.ModuleType('tools.qikvrt_self_host_provider')
        provider.static_read = mock.Mock(side_effect=AssertionError('forbidden fallback'))
        tools = types.ModuleType('tools')
        tools.qikvrt_self_host_provider = provider
        with mock.patch.dict(sys.modules, {'tools': tools, 'tools.qikvrt_self_host_provider': provider}), \
             mock.patch.object(module, 'env', {'QIKVRT_STATIC_BINDING_FILE': '/unused', 'QIKVRT_STATIC_BINDING_SHA256': 'c' * 64}):
            self.assertEqual(module.read_ssh(), {'state': 'HOLD_PROVIDER_RECOVERY_READBACK_UNAVAILABLE'})
        provider.static_read.assert_not_called()


if __name__ == '__main__':
    unittest.main()
