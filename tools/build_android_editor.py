"""Build and check an Android editor derived from a checked firmware/editor bundle.

    python tools/build_android_editor.py --bundle build/release-parts/editor --output build/android-editor

Android identity/compatible editor version come from app/android/release.json.
Outputs must be fresh directories under build/. Requires Node 22+, JDK 21 and
Android SDK platform/build-tools 36. Signing is explicit and external to Git.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_mini_dev_editor as editor  # noqa: E402
from tools import android_ble_adapter, android_files_adapter, android_patchstorage_adapter  # noqa: E402

ADAPTERS = (android_ble_adapter, android_files_adapter, android_patchstorage_adapter)
PACKAGE = 'com.hyperrig.editor'
RECORD = 'android-build.json'
LICENSES = ('LICENSE.md', 'NOTICE.md', 'THIRD_PARTY_LICENSES.md')
SIGNING_ENV = ('HYPERRIG_ANDROID_KEYSTORE', 'HYPERRIG_ANDROID_KEY_ALIAS',
               'HYPERRIG_ANDROID_STORE_PASSWORD', 'HYPERRIG_ANDROID_KEY_PASSWORD',
               'HYPERRIG_ANDROID_SIGNER_SHA256')
IGNORE = shutil.ignore_patterns('node_modules', 'www', '.gradle', 'build', 'local.properties', 'assets',
                               '.env*', '*.jks', '*.keystore', '*.p12', '*.pfx', '*.pem', '*.key',
                               'keystore.properties', 'signing.properties', 'credentials.json')
RUNTIME_ASSETS = {'capacitor.js', 'capacitor_plugins.js', 'cordova.js', 'cordova_plugins.js'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8')


def release_info(version_code=None):
    info = json.loads((ROOT / 'app/android/release.json').read_bytes())
    version_pattern = r'(?:0|[1-9][0-9]{0,2})\.(?:0|[1-9][0-9]{0,2})\.(?:0|[1-9][0-9]{0,2})'
    for key in ('version', 'editor_version'):
        editor.require(isinstance(info.get(key), str) and re.fullmatch(version_pattern, info[key]),
                       f'invalid Android release {key}')
    code = info.get('version_code') if version_code is None else version_code
    editor.require(type(code) is int and 1 <= code <= 2100000000, 'invalid Android versionCode')
    return {'version': info['version'], 'version_code': code, 'editor_version': info['editor_version']}


def tone_key(path):
    if path is None:
        return None
    key = Path(path).read_text(encoding='utf-8').strip()
    editor.require(re.fullmatch(r't3k_pub_[A-Za-z0-9_-]{6,200}', key), 'this is not a publishable TONE3000 key')
    return key


def mobile_tone(source, key):
    if key is None:
        return source
    editor.require(isinstance(key, str) and re.fullmatch(r't3k_pub_[A-Za-z0-9_-]{6,200}', key),
                   'this is not a publishable TONE3000 key')
    old = b'if (location.protocol !== "hyperrig:") return;'
    editor.require(source.count(old) == 1, 'unexpected TONE3000 editor interface')
    picture = b'src: "tone3000/picture?id=" + tone.id'
    editor.require(source.count(picture) == 1, 'unexpected TONE3000 picture interface')
    adapter = (ROOT / 'app/android/tone3000-mobile.js').read_bytes()
    prefix = b'globalThis.HYPERRIG_TONE3000_KEY=' + json.dumps(key).encode('ascii') + b';\n'
    return prefix + adapter + b'\n' + source.replace(old, b'if (location.protocol !== "hyperrig:" && !window.Capacitor?.isNativePlatform?.()) return;').replace(
        picture, b'src: (globalThis.hyperrigTonePicture?.() || "tone3000/picture?id=" + tone.id)')


def mobile_identity(source, info):
    old = b'{ const e = $("relNo"); if (e) e.textContent = relNum(PAGE_RELEASE); }'
    editor.require(source.count(old) == 1, 'unexpected Android version badge interface')
    label = json.dumps('Android ' + info['version']).encode('ascii')
    title = json.dumps('Compatible pedal firmware: ' + info['editor_version']).encode('ascii')
    new = b'{ const e = $("relNo"); if (e) { e.textContent = ' + label + b'; e.title = ' + title + b'; } }'
    return source.replace(old, new)


def android_source_hashes():
    source = ROOT / 'app/android'
    names = ('release.json', 'package.json', 'package-lock.json', 'capacitor.config.json',
             'android/build.gradle', 'android/settings.gradle', 'android/variables.gradle',
             'android/gradle.properties', 'android/app/build.gradle',
             'android/gradle/wrapper/gradle-wrapper.properties', 'android/gradle/wrapper/gradle-wrapper.jar')
    paths = [source / name for name in names]
    main = source / 'android/app/src/main'
    paths += [path for path in main.rglob('*') if path.suffix in ('.java', '.kt', '.xml', '.png', '.webp')
              and 'assets' not in path.relative_to(main).parts]
    return {path.relative_to(source).as_posix(): sha(path.read_bytes()) for path in sorted(paths) if path.is_file()}


def payload(bundle, key=None, build_type='debug', version_code=None):
    """Recompute the complete expected Android web payload, never modifying its source."""
    editor.require(build_type in ('debug', 'release'), 'invalid Android build type')
    bundle = Path(bundle).resolve()
    editor.check(bundle)
    meta = json.loads((bundle / 'bundle.json').read_bytes())
    info = release_info(version_code)
    product = meta['area'].get('product', {})
    editor.require(product.get('version') == info['editor_version'], 'the editor does not match the Android compatibility baseline')
    files = {}
    for path in sorted((bundle / 'editor/web').rglob('*')):
        if path.is_file():
            name = path.relative_to(bundle / 'editor/web').as_posix()
            source = path.read_bytes()
            if name == 'product-tone3000.js':
                source = mobile_tone(source, key)
            for adapter in ADAPTERS:
                source = adapter.adapt(name, source)
            if name == 'tank-mini.html':
                source = mobile_identity(source, info)
            files[name] = source
    for name in LICENSES:
        target = 'licenses/' + name
        editor.require(target not in files, f'Android asset collision: {target}')
        files[target] = (bundle / 'editor' / name).read_bytes()
    for name, path in (('licenses/HYPERRIG_LICENSE.md', ROOT / 'LICENSE.md'),
                       ('licenses/ANDROID_THIRD_PARTY_NOTICES.md', ROOT / 'app/android/THIRD_PARTY_NOTICES.md'),
                       ('licenses/native-dependencies.json', ROOT / 'app/android/native-dependencies.json')):
        editor.require(name not in files, f'Android asset collision: {name}')
        files[name] = path.read_bytes()
    for adapter in ADAPTERS:
        for name, source in adapter.extra_files().items():
            path = PurePosixPath(name)
            editor.require(name and not path.is_absolute() and '..' not in path.parts
                           and '\\' not in name and ':' not in name and name not in files,
                           'invalid or duplicate Android adapter asset')
            files[name] = source
    editor.require(RECORD not in files, 'Android provenance asset collision')
    record = {'schema': 1, 'kind': 'hyperrig-android-editor', 'application_id': PACKAGE,
              'app_version': info['version'], 'version_code': info['version_code'], 'build_type': build_type,
              'firmware': product, 'area_sha256': meta['area'].get('area_sha256'),
              'editor_revision': meta.get('revision'), 'source_bundle_sha256': sha((bundle / 'bundle.json').read_bytes()),
              'builder_sha256': sha(Path(__file__).read_bytes()), 'android_sources_sha256': android_source_hashes(),
              'tone3000_enabled': key is not None, 'patchstorage_enabled': android_patchstorage_adapter in ADAPTERS,
              'files_sha256': {name: sha(data) for name, data in sorted(files.items())}}
    files[RECORD] = json_bytes(record)
    return info, files


def prepare(bundle, output, key=None, *, build_type='debug', version_code=None):
    output = Path(output).resolve()
    editor.require(output.is_relative_to(ROOT / 'build') and not output.exists(), 'use a fresh directory under build/')
    info, files = payload(bundle, key, build_type, version_code)
    shutil.copytree(ROOT / 'app/android', output, ignore=IGNORE)
    for name, data in files.items():
        target = output / 'www' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return info['version']


def sdk_tool(name):
    sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
    editor.require(sdk, 'ANDROID_HOME or ANDROID_SDK_ROOT must name the Android SDK')
    tool = Path(sdk) / 'build-tools/36.0.0' / (name + ('.exe' if os.name == 'nt' else ''))
    editor.require(tool.is_file(), f'Android build-tools 36.0.0 {name} is required')
    return str(tool)


def java_command():
    home = os.environ.get('JAVA_HOME')
    editor.require(home, 'JAVA_HOME must name JDK 21')
    java = Path(home) / 'bin' / ('java.exe' if os.name == 'nt' else 'java')
    editor.require(java.is_file(), 'JAVA_HOME does not contain java')
    return str(java)


def apksigner_command():
    jar = Path(sdk_tool('aapt')).parent / 'lib/apksigner.jar'
    editor.require(jar.is_file(), 'Android apksigner is required')
    return [java_command(), '-jar', str(jar)]


def unsigned_environment():
    # Dependency installers and build plugins must not inherit signing secrets.
    return {key: value for key, value in os.environ.items() if key not in SIGNING_ENV}


def fingerprint(value):
    result = (value or '').replace(':', '').lower()
    editor.require(re.fullmatch(r'[0-9a-f]{64}', result), 'expected signing certificate SHA-256 is required')
    return result


def signing_config():
    editor.require(all(os.environ.get(name) for name in SIGNING_ENV), 'release signing requires all documented HYPERRIG_ANDROID signing variables')
    store = Path(os.environ['HYPERRIG_ANDROID_KEYSTORE']).resolve()
    editor.require(store.is_file() and not store.is_relative_to(ROOT / 'app/android'),
                   'the signing keystore must exist outside the Android source tree')
    return {'store': str(store), 'alias': os.environ['HYPERRIG_ANDROID_KEY_ALIAS'],
            'fingerprint': fingerprint(os.environ['HYPERRIG_ANDROID_SIGNER_SHA256'])}


def check_signature(apk, expected_signer):
    expected_signer = fingerprint(expected_signer)
    result = subprocess.check_output([*apksigner_command(), 'verify', '--verbose', '--print-certs', str(apk)],
                                     env=unsigned_environment(), text=True, encoding='utf-8')
    signers = re.findall(r'^Signer #[0-9]+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$', result, re.M)
    editor.require(len(signers) == 1 and signers[0].lower() == expected_signer, 'APK signing certificate differs')


def build(bundle, output, key=None, *, build_type='debug', version_code=None):
    info = release_info(version_code)
    if build_type == 'release':
        editor.require(key is not None, 'Android release requires the publishable TONE3000 key')
    signing = signing_config() if build_type == 'release' else None
    environment = unsigned_environment()
    npm = shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
    node = shutil.which('node')
    editor.require(npm and node, 'Node.js and npm are required')
    node_version = subprocess.check_output([node, '--version'], env=environment, text=True).strip()
    editor.require(re.fullmatch(r'v\d+\.\d+\.\d+', node_version) and int(node_version[1:].split('.')[0]) >= 22,
                   'Node.js 22 or newer is required')
    java_version = subprocess.check_output([java_command(), '-version'], env=environment, stderr=subprocess.STDOUT, text=True)
    editor.require(re.search(r'version "21[.\"]', java_version), 'JDK 21 is required for this Android build')
    sdk_tool('aapt')
    output = Path(output).resolve()
    if signing:
        editor.require(not Path(signing['store']).is_relative_to(output), 'keep the release keystore outside the output tree')
    prepare(bundle, output, key, build_type=build_type, version_code=version_code)
    subprocess.run([npm, 'ci', '--ignore-scripts', '--no-audit', '--no-fund'], cwd=output, env=environment, check=True)
    subprocess.run([npm, 'exec', '--no', '--', 'cap', 'sync', 'android'], cwd=output, env=environment, check=True)
    gradle = output / 'android' / ('gradlew.bat' if os.name == 'nt' else 'gradlew')
    subprocess.run([str(gradle), f':app:assemble{build_type.title()}', f'-PhyperrigVersion={info["version"]}',
                    f'-PhyperrigVersionCode={info["version_code"]}', '--console', 'plain', '--no-daemon'],
                   cwd=gradle.parent, env=environment, check=True)
    source_name = 'app-debug.apk' if build_type == 'debug' else 'app-release-unsigned.apk'
    source = output / 'android/app/build/outputs/apk' / build_type / source_name
    editor.require(source.is_file(), 'Gradle did not produce the expected APK')
    apk = output / f'HyperRig-{info["version"]}-{build_type}.apk'
    if signing:
        check_contents(bundle, source, key, build_type=build_type, version_code=version_code)
        subprocess.run([sdk_tool('zipalign'), '-c', '-P', '16', '4', str(source)], env=environment, check=True)
        subprocess.run([*apksigner_command(), 'sign', '--ks', signing['store'], '--ks-key-alias', signing['alias'],
                        '--ks-pass', 'env:HYPERRIG_ANDROID_STORE_PASSWORD', '--key-pass', 'env:HYPERRIG_ANDROID_KEY_PASSWORD',
                        '--out', str(apk), str(source)], check=True)
    else:
        shutil.copy2(source, apk)
    check(bundle, apk, key, build_type=build_type, version_code=version_code,
          expected_signer=signing['fingerprint'] if signing else None)
    report = {'result': 'pass', 'apk': apk.name, 'apk_sha256': sha(apk.read_bytes()),
              'app_version': info['version'], 'version_code': info['version_code'], 'build_type': build_type,
              'provenance_sha256': sha((output / 'www' / RECORD).read_bytes()),
              'release_signer_sha256': signing['fingerprint'] if signing else None,
              'tone3000_enabled': key is not None, 'patchstorage_enabled': android_patchstorage_adapter in ADAPTERS, 'device_tested': False}
    (output / 'apk-check.json').write_bytes(json_bytes(report))
    return apk


def check(bundle, apk, key=None, *, build_type='debug', version_code=None, expected_signer=None):
    """Check derived web assets, provenance, manifest, and release signing identity."""
    if build_type == 'release':
        editor.require(key is not None, 'Android release requires the publishable TONE3000 key')
        expected_signer = fingerprint(expected_signer or os.environ.get('HYPERRIG_ANDROID_SIGNER_SHA256'))
    check_contents(bundle, apk, key, build_type=build_type, version_code=version_code)
    if build_type == 'release':
        check_signature(apk, expected_signer)
    return 'pass'


def check_contents(bundle, apk, key=None, *, build_type='debug', version_code=None):
    """Inspect unsigned release contents before letting the signing process read them."""
    info, files = payload(bundle, key, build_type, version_code)
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        editor.require(len(names) == len(set(names)), 'duplicate APK entries')
        public = {name[len('assets/public/'):] for name in names if name.startswith('assets/public/') and not name.endswith('/')}
        editor.require(set(files) <= public and public - set(files) <= RUNTIME_ASSETS, 'unexpected or missing APK web assets')
        for name, expected in files.items():
            editor.require(archive.read('assets/public/' + name) == expected, f'APK editor differs: {name}')
        plugins = json.loads(archive.read('assets/capacitor.plugins.json'))
        editor.require(any(p.get('classpath') == 'com.capacitorjs.community.plugins.bluetoothle.BluetoothLe' for p in plugins),
                       'Bluetooth plugin is missing')
        if key:
            for suffix in ('.BrowserPlugin', '.AppPlugin'):
                editor.require(any(p.get('classpath', '').endswith(suffix) for p in plugins), f'TONE3000 plugin is missing: {suffix}')
        editor.require('AndroidManifest.xml' in names, 'Android manifest is missing')
        # a Raspberry Pi with HyperRig is reached by a WebSocket without TLS from the app's own https page (app/mini/product-pi.js)
        editor.require('assets/capacitor.config.json' in names, 'Capacitor configuration is missing')
        config = json.loads(archive.read('assets/capacitor.config.json'))
        editor.require((config.get('android') or {}).get('allowMixedContent') is True, 'the web view must reach a Raspberry Pi: allowMixedContent')
    inspect_manifest(apk, info['version'], bool(key), info['version_code'], build_type)
    return 'pass'


def inspect_manifest(apk, version, tone_enabled, version_code, build_type):
    aapt = sdk_tool('aapt')
    environment = unsigned_environment()
    badging = subprocess.check_output([aapt, 'dump', 'badging', str(apk)], env=environment, text=True, encoding='utf-8')
    manifest = subprocess.check_output([aapt, 'dump', 'xmltree', str(apk), 'AndroidManifest.xml'],
                                       env=environment, text=True, encoding='utf-8')
    package = re.search(r"^package: name='([^']+)' versionCode='([^']+)' versionName='([^']*)'", badging, re.M)
    editor.require(package and package.groups() == (PACKAGE, str(version_code), version), 'APK package, version or versionCode differs')
    editor.require(re.search(r'android:allowBackup\([^\n]+\)=\(type 0x12\)0x0\b', manifest), 'Android backup must be disabled')
    editor.require(re.search(r'android:networkSecurityConfig\([^\n]+\)=@0x[0-9a-fA-F]+\b', manifest), 'the network security configuration is missing')
    debug = re.search(r'android:debuggable\([^\n]+\)=\(type 0x12\)(0x[0-9a-fA-F]+)\b', manifest)
    debuggable = bool(debug and int(debug[1], 16))
    editor.require(debuggable == (build_type == 'debug'), 'APK debuggable state differs from the requested build type')
    if tone_enabled:
        for name, value in (('scheme', PACKAGE), ('host', 'tone3000'), ('path', '/callback')):
            editor.require(re.search(r'android:' + name + r'\([^\n]+\)="' + re.escape(value) + r'"', manifest),
                           'TONE3000 callback is missing')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--tone3000-key', type=Path, help='file containing the publishable TONE3000 key; omitted means disabled')
    parser.add_argument('--release', action='store_true', help='build/check a signed, non-debuggable release APK')
    parser.add_argument('--version-code', type=int, help='explicit monotonic APK revision (default: release.json)')
    parser.add_argument('--signer-sha256', help='expected release certificate SHA-256 for --check; never a private key')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--output', type=Path)
    action.add_argument('--check', type=Path)
    args = parser.parse_args()
    if args.signer_sha256 and not (args.check and args.release):
        parser.error('--signer-sha256 requires --check --release')
    key = tone_key(args.tone3000_key)
    options = {'build_type': 'release' if args.release else 'debug', 'version_code': args.version_code}
    print(check(args.bundle, args.check, key, expected_signer=args.signer_sha256, **options) if args.check
          else build(args.bundle, args.output, key, **options))


if __name__ == '__main__':
    main()
