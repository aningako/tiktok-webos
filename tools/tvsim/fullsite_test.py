#!/usr/bin/env python3
"""Full-site hooks against a stand-in with TikTok's Dec 2026 page structure (random class names). Own server on :8092."""
import json, os, subprocess, sys, tempfile, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run
B, bad = 'http://127.0.0.1:8092', []
def check(n, ok, i=''):
    print('PASS' if ok else 'FAIL', n, i)
    if not ok: bad.append(n)
srv = subprocess.Popen(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.js'), '--port', '8092'], stdout=subprocess.DEVNULL)
ch = subprocess.Popen(['chromium', '--headless=new', '--remote-debugging-port=9336', '--user-data-dir=' + tempfile.mkdtemp(prefix='tvsim-'), '--autoplay-policy=no-user-gesture-required', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(80):
        try: pages = json.load(urllib.request.urlopen('http://127.0.0.1:9336/json', timeout=2)); break
        except Exception: time.sleep(0.25)
    c = run.CDP([p for p in pages if p['type'] == 'page'][0]['webSocketDebuggerUrl'])
    c.call('Runtime.enable'); c.call('Page.enable'); c.call('Emulation.setDeviceMetricsOverride', width=1280, height=720, deviceScaleFactor=1, mobile=False)
    c.call('Page.navigate', url=B + '/foryou'); c.pump(1); c.js(run.SCRIPT + ';1'); c.pump(1.5)
    rect = lambda q: c.js("(function(){var r=document.querySelector('%s').getBoundingClientRect();return [r.left,r.top,r.width,r.height].map(Math.round)})()" % q)
    at = lambda: c.js("Math.round(document.getElementById('column-list-container').scrollTop/720)")
    check('video edge to edge', rect('#one-column-item-0') == [0, 0, 1280, 720] and rect('#column-list-container') == [0, 0, 1280, 720], rect('#one-column-item-0'))
    check('menu hidden', rect('.nav')[0] == -240)
    c.key('BACK'); c.pump(.3); check('Back opens the menu', rect('.nav')[0] == 0)
    c.key('RIGHT'); c.pump(.3); check('Right closes it', rect('.nav')[0] == -240)
    nxt = "document.querySelector('[data-e2e=feed-navigation-next]').click()"
    c.js(nxt); c.pump(5); check('LIVE card stays for a few seconds', at() == 1)
    c.pump(6); check('then is skipped', at() == 2, at())
    c.js(nxt); c.pump(8); check('failed video is skipped', at() == 4, at())
    def reload(): c.call('Page.navigate', url=B + '/foryou'); c.pump(1); c.js(run.SCRIPT + ';1'); c.pump(4)
    M = "document.querySelector('video').muted"
    reload(); check('sound turned on by itself', c.js(M) is False)
    c.key('LEFT', wait=1.5); check('Left mutes', c.js(M) is True); reload(); check('own mute choice kept', c.js(M) is True)
    check('player setting answered', c.js("(function(){var e={};e.playerOpenMse='v1';e.playerUpgrade={a:1};return JSON.stringify([e,Object.keys({})])})()") == '[{"playerOpenMse":"v0","playerUpgrade":{"a":1,"closeMSE":true}},[]]')
    check('only the slow plugin is left out', c.js("(function(){var P=[{name:'multiplex'},{name:'x'}],o={container:1,playsInline:true},q={};o.plugins=P;q.plugins=P;return [o.plugins.length,q.plugins.length,q.plugins===P]})()") == [1, 2, True])
    check('no JS errors', not [e for e in c.events if e.get('method') == 'Runtime.exceptionThrown'])
finally:
    ch.kill(); srv.kill()
print('FAILED: ' + ', '.join(bad) if bad else 'all passed'); sys.exit(bool(bad))
