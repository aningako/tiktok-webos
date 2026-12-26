#!/usr/bin/env python3
"""Checks for 2.7.0: subtitles, finished dramas, resume after an app switch, early episode batch, mid-video stall.
Starts its own server (--stall, port 8091) and Chromium."""
import json, os, subprocess, sys, tempfile, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run
BASE, bad = 'http://127.0.0.1:8091', []
run.KEYS['YELLOW'] = 405


def check(name, ok, info=''):
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, info))
    if not ok: bad.append(name)


prof = tempfile.mkdtemp(prefix='tvsim-')
srv = subprocess.Popen(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.js'), '--port', '8091', '--stall'], stdout=subprocess.DEVNULL)
chrome = subprocess.Popen(['chromium', '--headless=new', '--remote-debugging-port=9335', '--window-size=1280,720', '--user-data-dir=' + prof,
                           '--autoplay-policy=no-user-gesture-required', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(80):
        try: pages = json.load(urllib.request.urlopen('http://127.0.0.1:9335/json', timeout=2)); break
        except Exception: time.sleep(0.25)
    c = run.CDP([p for p in pages if p['type'] == 'page'][0]['webSocketDebuggerUrl'])
    c.call('Runtime.enable'); c.call('Page.enable')
    c.call('Emulation.setDeviceMetricsOverride', width=1280, height=720, deviceScaleFactor=1, mobile=False)
    c.call('Page.navigate', url=BASE + '/robots.txt'); c.pump(1)
    c.js("""localStorage.clear(); localStorage.tvSubs = 'true'; localStorage.tvCtx = JSON.stringify({region:'PH',language:'en',login:true,wid:'1',sdk:'/mock/sdk.js'});
      localStorage.tvProgress = JSON.stringify({
        7001:{ep:21,num:21,t:0,at:5,name:'OLD FINISHED',au:'901'}, 7002:{ep:29,num:45,t:0,at:4,name:'HALFWAY',cover:'/expired.avif',au:'902'},
        7003:{ep:45,num:45,t:0,at:3,done:false,name:'AT LAST EP',cover:'/expired2.avif',au:'903'}}); 1""")
    c.call('Page.navigate', url=BASE + '/robots.txt?tv=1'); c.pump(1.5)
    c.js(run.SCRIPT + ';1'); c.pump(3)
    row0 = "[].map.call(document.querySelectorAll('.tv-row')[0].querySelectorAll('.tv-card .t'),function(e){return e.textContent})"
    names = c.js(row0)
    check('finished drama hidden from Continue', 'OLD FINISHED' not in names and names[:2] == ['HALFWAY', 'AT LAST EP'], names)
    check('recommendations from the finished drama', 'OLD FINISHED' in c.js("document.querySelectorAll('.tv-row')[1].textContent"))
    img = c.js("[].map.call(document.querySelectorAll('.tv-row')[0].querySelectorAll('img'),function(i){return i.naturalWidth>0}).slice(0,2)")
    saved = c.js("Object.values(JSON.parse(localStorage.tvProgress)).filter(function(p){return /^data:/.test(p.cover||'')}).length")
    check('expired covers replaced and saved', img == [True, True] and saved == 2, (img, saved))
    V, SUB = "document.getElementById('tv-video')", "document.querySelector('#tv-sub span').textContent"
    t = lambda: c.js(V + '.currentTime')
    HINT = "document.querySelector('#tv-ov .h').textContent"
    eps = lambda: json.load(urllib.request.urlopen(BASE + '/__counts')).get('/api/drama/episode/item_list/', 0)
    c.key('OK'); c.pump(3)
    check('subtitle drawn (English, tags removed)', str(c.js(SUB)).startswith('eng line') and '<b>' in c.js(SUB) and '<i>' not in c.js(SUB), repr(c.js(SUB)))
    c.shot('27-subtitles')
    c.key('YELLOW'); check('yellow turns them off', c.js(SUB) == '' and 'off' in c.js(HINT) and c.js('localStorage.tvSubs') == 'false')
    c.js("document.querySelector('#tv-ov .h').click()"); c.pump(.6); check('label click turns them on', c.js(SUB) != '' and not c.js(V + '.paused'))
    c.pump(2); check('second episode batch fetched early', eps() == 2, eps())
    c.js("Object.defineProperty(document,'hidden',{configurable:true,get:function(){return window.__h}});window.__h=true;document.getElementById('tv-video').pause();document.dispatchEvent(new Event('visibilitychange'))"); c.pump(.5)
    was = c.js(V + '.paused')
    c.js("window.__h=false;document.dispatchEvent(new Event('visibilitychange'))"); c.pump(1)
    check('pauses when hidden, resumes after', was is True and c.js(V + '.paused') is False)
    c.key('OK'); c.js("window.__h=true;document.dispatchEvent(new Event('visibilitychange'));window.__h=false;document.dispatchEvent(new Event('visibilitychange'))"); c.pump(.5)
    check('stays paused if the user paused it', c.js(V + '.paused') is True)
    c.key('OK')
    dur, prev, hung, ok = c.js(V + '.duration'), t(), None, False
    for _ in range(45):
        c.pump(1); now = t()
        if hung is None and now == prev: hung = now
        if hung is not None and now > hung + 1: ok = True; break
        if hung is None and 'Episode 29' not in str(c.js("document.querySelector('#tv-ov .d').textContent")): break
        prev = now
    check('stalled video reconnects at the same spot', ok, 'stalled at %s, now %s of %s' % (hung, t(), dur))
    c.key('DOWN'); c.pump(2); check('episode 30: no subtitles, none left over', c.js(SUB) == '' and 'No subtitles' in c.js(HINT))
    c.key('BACK'); c.key('BACK'); c.pump(1)
    c.js("[].filter.call(document.querySelectorAll('.tv-card'),function(e){return /AT LAST EP/.test(e.textContent)})[0].click()"); c.pump(2.5)
    c.js(V + '.dispatchEvent(new Event("ended"))'); c.pump(1)
    check('finished drama offers Watch again', 'Watch again' in str(c.js("(document.querySelector('#tv-drama .btn')||{}).textContent")))
    c.key('BACK'); c.pump(1); check('and leaves Continue watching', 'AT LAST EP' not in c.js(row0), c.js(row0))
    def restart(): c.call('Page.navigate', url=BASE + '/robots.txt?tv=1'); c.pump(1.5); c.js(run.SCRIPT + ';1'); c.pump(3)
    SCR = "document.getElementById('tv-player').style.display"
    c.key('BACK'); c.js("document.querySelector('#tv-rows .tv-card').click()"); c.pump(6.5)
    mark = c.js('localStorage.tvPlaying'); restart()
    check('closed mid-episode: next start carries on', c.js(SCR) == 'block' and c.js(V + '.currentTime') > 0, mark)
    c.pump(3); c.key('BACK'); c.pump(.5); restart(); check('left with Back: next start is home', c.js(SCR) != 'block')
    check('no JS errors', not [e for e in c.events if e.get('method') == 'Runtime.exceptionThrown'])
finally:
    chrome.kill(); srv.kill()
print('\n%s' % ('FAILED: ' + ', '.join(bad) if bad else 'all passed')); sys.exit(bool(bad))
