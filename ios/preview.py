"""Build RB for an installed Mac iPhone simulator. Never uploads, signs a release or distributes."""
import argparse
import json
from pathlib import Path
import plistlib
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'build'
SHOTS = ('ask','plan','recipes','dish','cook','shop','share','scan','offline')


def run(*args, read=False):
    return subprocess.run([str(x) for x in args], cwd=ROOT, check=True, text=True,
                          stdout=subprocess.PIPE if read else None).stdout


def choose_device(devices, requested=None, booted=False):
    choices = []
    for runtime, rows in devices.items():
        match = re.search(r'\.iOS-(\d+)(?:-(\d+))?', runtime)
        if not match or int(match[1]) < 17:
            continue
        for device in rows:
            if not device.get('isAvailable') or not device['name'].startswith('iPhone'):
                continue
            active = device.get('state') == 'Booted'
            if booted and not active:
                continue
            if requested and requested not in (device['name'],device['udid']):
                continue
            score = (active, int(match[1]), int(match[2] or 0), 'Pro Max' in device['name'], device['name'])
            choices.append((score, device))
    if not choices:
        raise SystemExit('Install an iOS 17+ iPhone simulator in Xcode, or specify one with --device.')
    if booted and len(choices)>1:
        raise SystemExit('Several iPhones are running. Choose the active simulator with --device and its UDID.')
    return max(choices, key=lambda pair:pair[0])[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', choices=('run','test','build','screenshot','devices'), nargs='?', default='run')
    parser.add_argument('shot', nargs='?', choices=SHOTS)
    parser.add_argument('--device', help='Simulator name or UDID. Prefers a booted iPhone by default.')
    args = parser.parse_args()
    if args.task=='screenshot' and not args.shot:
        parser.error('Pick a screen name, for example screenshot plan')
    if args.shot and args.task!='screenshot':
        parser.error('Use a screen name only with screenshot')
    if sys.platform!='darwin':
        raise SystemExit('This command needs macOS and Xcode. To try the web build, use the RB beta link.')
    version = run('xcodebuild','-version',read=True)
    print(version.strip())
    if not (tool := re.search(r'Xcode (\d+)',version)) or int(tool[1]) < 26:
        raise SystemExit('Select Xcode 26 or later and an iOS SDK before continuing.')
    if args.task=='devices':
        run('xcrun','simctl','list','devices','available')
        return
    devices = json.loads(run('xcrun','simctl','list','devices','available','--json',read=True))['devices']
    phone = choose_device(devices,args.device,booted=args.task=='screenshot')
    udid = phone['udid']
    print(f"{phone['name']} · {udid}",flush=True)
    if args.task=='screenshot':
        folder = OUT / 'screens'
        folder.mkdir(parents=True,exist_ok=True)
        output = folder / (args.shot+'.png')
        if output.exists():
            raise SystemExit(f'{output} already exists. Move that capture before recording a new one.')
        run('xcrun','simctl','io',udid,'screenshot','--type=png',output)
        print(f'Review the full simulator screen for private data before use · {output}')
        return
    target = ['xcodebuild','-project','RBKitchen.xcodeproj','-scheme','RBKitchen',
              '-configuration','Debug','-destination',f'platform=iOS Simulator,id={udid}',
              '-derivedDataPath',OUT / 'DerivedData']
    if args.task=='test':
        run(*target,'test')
        return
    run(*target,'build')
    if args.task=='build':
        return
    binary = OUT / 'DerivedData/Build/Products/Debug-iphonesimulator/RBKitchen.app'
    meta = plistlib.loads((binary / 'Info.plist').read_bytes())
    if not meta.get('RBHost') or meta['RBHost'].endswith('.example'):
        raise SystemExit('Set RB_HOST for the Debug configuration before running.')
    run('xcrun','simctl','bootstatus',udid,'-b')
    run('open','-a','Simulator','--args','-CurrentDeviceUDID',udid)
    run('xcrun','simctl','install',udid,binary)
    run('xcrun','simctl','launch',udid,meta['CFBundleIdentifier'])


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
    except FileNotFoundError as error:
        raise SystemExit(f'Check that Xcode and its command-line tools are installed. {error}') from None
