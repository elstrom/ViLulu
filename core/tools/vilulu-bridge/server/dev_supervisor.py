import os, sys, time, subprocess, urllib.request

def reload_extension():
    try:
        req = urllib.request.Request('http://127.0.0.1:2199/reload', data=b'{}', headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False

def restart_bridge():
    cmd_path = os.path.join(os.path.dirname(__file__), 'restart_bridge.cmd')
    if os.path.exists(cmd_path):
        subprocess.run([cmd_path], shell=True)

if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if mode == 'reload':
        print(reload_extension())
    elif mode == 'restart':
        restart_bridge()
    else:
        restart_bridge()
        time.sleep(2)
        print(reload_extension())
