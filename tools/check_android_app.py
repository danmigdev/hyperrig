"""Check a debug APK in a dedicated Android emulator; never select a physical device.

Requires the installed app, an explicitly named test AVD, adb and websocket-client.
Uses synthetic exports and read-only public service requests, never pedal writes or account login.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.page_driver import CDP  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--avd-name', default='AndroidReleaseTest')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'emulator-[0-9]+', args.serial):
        parser.error('only an explicitly selected emulator is permitted')
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / 'build') or out.exists():
        parser.error('use a fresh directory below build/')
    sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
    if not sdk:
        parser.error('Android SDK location is required')
    adb_path = Path(sdk) / 'platform-tools' / ('adb.exe' if os.name == 'nt' else 'adb')

    def adb(*command, binary=False, check=True):
        result = subprocess.run([str(adb_path), '-s', args.serial, *command], capture_output=True,
                                text=not binary, timeout=60, check=False)
        if check and result.returncode:
            detail = result.stderr.decode('utf-8', 'replace') if binary else result.stderr
            detail = re.sub(r't3k_pub_[A-Za-z0-9_-]+', '<redacted>', detail)
            raise RuntimeError('adb failed: ' + detail.strip()[:500])
        return result.stdout if binary else result.stdout.strip()

    identity = adb('emu', 'avd', 'name').splitlines()[0].strip()
    if identity != args.avd_name:
        parser.error('the selected emulator is not the dedicated test AVD')
    out.mkdir()
    report = {'native_emulator': True, 'physical_device': False, 'physical_ble': False,
              'account_login_completed': False, 'checks': []}
    forward = None
    cdp = None
    dump_number = 0

    def wait(expression, seconds=30):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if cdp.evaluate(expression):
                return
            time.sleep(0.15)
        raise AssertionError('Timed out waiting for the app state')

    def ui():
        nonlocal dump_number
        dump_number += 1
        remote = f'/data/local/tmp/hyperrig-{out.name}-ui-{dump_number}.xml'
        adb('shell', 'uiautomator', 'dump', remote)
        local = out / f'ui-{dump_number}.xml'
        adb('pull', remote, str(local))
        return ET.parse(local).getroot()

    def tap(node):
        values = list(map(int, re.findall(r'\d+', node.attrib['bounds'])))
        adb('shell', 'input', 'tap', str((values[0] + values[2]) // 2), str((values[1] + values[3]) // 2))

    def save_document(filename, content):
        cdp.evaluate('window.__nativeSaveResult=null; pioSaveFile(' + json.dumps(filename) + ',' +
                     json.dumps(json.dumps(content)) + ').then(v=>__nativeSaveResult=v,e=>__nativeSaveResult={error:String(e.message)}); true')
        tree = ui()
        save = next((node for node in tree.iter('node') if node.get('text', '').lower() == 'save' and node.get('enabled') == 'true'), None)
        assert save is not None, 'The Android document picker has no enabled Save action'
        tap(save)
        wait('window.__nativeSaveResult !== null')
        assert cdp.evaluate('__nativeSaveResult') == 'file'
        saved = out / filename
        adb('pull', '/sdcard/Download/' + filename, str(saved))
        assert json.loads(saved.read_bytes()) == content

    try:
        report['android_api'] = adb('shell', 'getprop', 'ro.build.version.sdk')
        end = time.monotonic() + 30
        pid = ''
        while time.monotonic() < end:
            pid = adb('shell', 'pidof', 'com.hyperrig.editor', check=False)
            if re.fullmatch(r'[0-9]+', pid):
                break
            time.sleep(0.1)
        assert re.fullmatch(r'[0-9]+', pid), 'The installed test app is not running'
        forward = adb('forward', 'tcp:0', 'localabstract:webview_devtools_remote_' + pid)
        target = None
        end = time.monotonic() + 30
        while time.monotonic() < end:
            try:
                with urlopen(f'http://127.0.0.1:{forward}/json/list', timeout=2) as response:
                    targets = json.load(response)
                target = next(item for item in targets if item.get('url', '').startswith('https://localhost/'))
                break
            except (URLError, ConnectionError, StopIteration, json.JSONDecodeError):
                time.sleep(0.1)
        assert target is not None, 'The test app WebView did not become available'
        cdp = CDP(target['webSocketDebuggerUrl'])
        cdp.ws.settimeout(120)
        cdp.call('Runtime.enable')
        cdp.call('Page.enable')
        wait('document.readyState === "complete" && window.__urOk === true')
        state = cdp.evaluate('({version:document.getElementById("relNo").textContent, file:Capacitor.isPluginAvailable("FileSave"), http:Capacitor.isPluginAvailable("ServiceHttp"), patch:!!globalThis.hyperrigPatchstorageMobile})')
        assert state == {'version': 'Android 1.0.0', 'file': True, 'http': True, 'patch': True}, state
        report['checks'].append('native WebView loads and both custom plugins are registered')
        (out / 'app.png').write_bytes(adb('exec-out', 'screencap', '-p', binary=True))

        status = cdp.evaluate('Promise.all([fetch("patchstorage/status").then(r=>r.json()),fetch("tone3000/status").then(r=>r.json())])')
        assert all(item.get('available') for item in status), status
        assert not status[1].get('signedIn'), 'The dedicated test app unexpectedly has an account session'
        report['checks'].append('both service interfaces are enabled without a stored account token')
        invalid = cdp.evaluate('Capacitor.Plugins.ServiceHttp.request({url:"http://example.invalid/"}).then(()=>null,e=>e.code)')
        assert invalid == 'SERVICE_REQUEST_INVALID', invalid
        foreign = cdp.evaluate('Capacitor.Plugins.ServiceHttp.request({url:"https://patchstorage.com/",headers:{authorization:"Bearer synthetic"}}).then(()=>null,e=>e.code)')
        assert foreign == 'SERVICE_REQUEST_INVALID', foreign
        bounded = cdp.evaluate('Capacitor.Plugins.ServiceHttp.request({url:"https://patchstorage.com/api/beta/patches?platforms%5B%5D=12712&per_page=1",maxBytes:16}).then(()=>null,e=>e.code)')
        assert bounded == 'SERVICE_REQUEST_FAILED', bounded
        report['checks'].append('native HTTP rejects insecure/token-foreign requests and oversized service responses')

        result = cdp.evaluate('''(async()=>{
          const search=await (await fetch("patchstorage/search?page=1&order=new",{method:"POST"})).json();
          if(search.error)throw new Error(search.error.message);
          if(!Array.isArray(search.list))throw new Error("Missing result list");
          if(!search.list.length)return {count:0,download:false};
          const id=search.list[0].id;
          const detail=await (await fetch("patchstorage/patch?id="+id,{method:"POST"})).json();
          if(detail.error)throw new Error(detail.error.message);
          if(!detail.files.length)return {count:search.list.length,download:false};
          const file=await fetch("patchstorage/file?id="+id+"&file="+detail.files[0].id,{method:"POST"});
          if(!file.ok)throw new Error("File download failed");
          const parsed=JSON.parse(await file.text());
          if(parsed.format!=="hyperrig-preset")throw new Error("Unexpected preset format");
          return {count:search.list.length,download:true,attribution:!!detail.creator&&!!detail.license};
        })()''')
        report['patchstorage'] = result
        report['checks'].append('live Patchstorage search/details and available preset download through the native transport')

        filename = 'HyperRig-native-' + out.name + '.json'
        save_document(filename, {'check': 'native-save', 'value': 42})
        report['checks'].append('native document picker writes an independently retrieved UTF-8 JSON file before acknowledgement')

        cdp.evaluate('window.__nativeSaveResult=null; pioSaveFile("HyperRig-native-cancel.json","{}").then(v=>__nativeSaveResult=v,e=>__nativeSaveResult={error:String(e.message)}); true')
        ui()
        for _ in range(3):
            adb('shell', 'input', 'keyevent', '4')
            if cdp.evaluate('__nativeSaveResult !== null'):
                break
        wait('__nativeSaveResult !== null')
        assert cdp.evaluate('__nativeSaveResult') == 'cancel'
        report['checks'].append('native document-picker cancellation returns cancellation, not success')

        cdp.evaluate('''window.__oauthAddress=null;window.__oauthResult=null;
          window.__realBrowserOpen=Capacitor.Plugins.Browser.open;
          Capacitor.Plugins.Browser.open=options=>{__oauthAddress=options.url;return __realBrowserOpen(options);};
          fetch("tone3000/select?kind=capture",{method:"POST"}).then(r=>r.json()).then(v=>__oauthResult=v,e=>__oauthResult={error:String(e.message)});true''')
        wait('__oauthAddress !== null')
        cancel = cdp.evaluate('"com.hyperrig.editor://tone3000/callback?canceled=true&state="+encodeURIComponent(new URL(__oauthAddress).searchParams.get("state"))')
        adb('shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', shlex.quote(cancel), '-p', 'com.hyperrig.editor')
        wait('__oauthResult !== null')
        assert cdp.evaluate('__oauthResult.canceled === true'), 'OAuth cancellation was not delivered to the app'
        cdp.evaluate('Capacitor.Plugins.Browser.open=__realBrowserOpen;true')
        report['checks'].append('native browser launch and matching-state OAuth cancellation callback settle without signing in')
        wait('Capacitor.Plugins.App.getState().then(state => state.isActive)')
        save_document('HyperRig-after-oauth-' + out.name + '.json', {'check': 'after-oauth', 'value': 43})
        report['checks'].append('document saving still works after returning from the OAuth browser')
        report['result'] = 'pass'
    except Exception as error:
        report['result'] = 'fail'
        report['error'] = str(error)
        raise
    finally:
        if cdp:
            cdp.ws.close()
        if forward:
            adb('forward', '--remove', 'tcp:' + forward, check=False)
        (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
