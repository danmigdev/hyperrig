"""The installer simulator uses native Windows GCC when present and reports compiler failures fully."""
from types import SimpleNamespace

import pytest

from tools import check_installer as host


@pytest.mark.parametrize('platform,native,prefix,suffix', [
    ('nt', 'C:/toolchain/gcc.exe', ['C:/toolchain/gcc.exe'], '.exe'),
    ('nt', None, ['wsl.exe', '--distribution', 'Ubuntu', '--exec', 'gcc'], ''),
    ('posix', None, ['gcc'], ''),
])
def test_host_compiler_selection(tmp_path, monkeypatch, platform, native, prefix, suffix):
    calls = []
    monkeypatch.setattr(host, 'ROOT', tmp_path)
    monkeypatch.setattr(host, 'os', SimpleNamespace(name=platform))
    monkeypatch.setattr(host, 'shutil', SimpleNamespace(which=lambda name: native))

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    monkeypatch.setattr(host, 'subprocess', SimpleNamespace(run=run))
    binary = host.engine(tmp_path / 'host')
    command, options = calls[0]
    assert binary == 'host/host_server' + suffix
    assert command[:len(prefix)] == prefix
    assert command[-2:] == ['-o', binary]
    assert list(host.SOURCES) == command[-4:-2]
    assert options['cwd'] == tmp_path
    assert options['capture_output'] and options['text'] and options['errors'] == 'replace'


def test_compiler_failure_includes_stdout(tmp_path, monkeypatch):
    monkeypatch.setattr(host, 'ROOT', tmp_path)
    monkeypatch.setattr(host, 'os', SimpleNamespace(name='nt'))
    monkeypatch.setattr(host, 'shutil', SimpleNamespace(which=lambda name: None))
    monkeypatch.setattr(host, 'subprocess', SimpleNamespace(run=lambda *args, **kwargs:
                        SimpleNamespace(returncode=1, stdout='The requested distribution is not installed.', stderr='')))
    with pytest.raises(SystemExit) as caught:
        host.engine(tmp_path / 'host')
    message = str(caught.value)
    assert 'compilation failed (1)' in message
    assert 'wsl.exe' in message and 'distribution is not installed' in message
