# DJI RoboMaster S1 boot-persistence hook (see repo README: "Boot integrity").
#
# Installed in TWO locations (python auto-imports the first `sitecustomize`
# found on sys.path; site-packages is always on it, PYTHONPATH dirs come first):
#   /data/python_files/lib/python3.6/site-packages/sitecustomize.py  <- anchor,
#       survives OTA reflash (updater-script never touches /data/python_files)
#   /data/dji_scratch/lib/sitecustomize.py
#       survives dji_sys re-extract (cp -rf keeps extra files), but an OTA
#       reflash does `rm -rf /data/dji_scratch` -> the site-packages copy then
#       self-heals this one back on the next boot.
# Backup copy: /data/dropbear/sitecustomize.bak (untouched by both wipe paths).
#
# Effects: sets kernel hostname, starts dropbear SSH if port 22 is closed.
import os
import shutil
import socket
import subprocess

HOSTNAME = "robomaster"
DROPBEAR = "/data/dropbear/dropbear"
LOGFILE = "/data/dropbear/hook.log"
BACKUP = "/data/dropbear/sitecustomize.bak"
COPIES = [
    "/data/python_files/lib/python3.6/site-packages/sitecustomize.py",
    "/data/dji_scratch/lib/sitecustomize.py",
]


def _log(msg):
    try:
        with open(LOGFILE, "a") as f:
            f.write(msg + "\n")
    except OSError:
        pass


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def _selfheal():
    me = _read(__file__)
    if me is None:
        return
    if _read(BACKUP) != me:
        try:
            with open(BACKUP, "w") as f:
                f.write(me)
        except OSError:
            pass
    for path in COPIES:
        if _read(path) != me and os.path.isdir(os.path.dirname(path)):
            try:
                with open(path, "w") as f:
                    f.write(me)
                os.chmod(path, 0o644)
            except OSError:
                pass


def _boot_extras():
    try:
        with open("/proc/sys/kernel/hostname", "w") as f:
            f.write(HOSTNAME + "\n")
        subprocess.call(["/system/bin/setprop", "net.hostname", HOSTNAME])
    except OSError:
        pass
    try:
        s = socket.create_connection(("127.0.0.1", 22), timeout=1)
        s.close()
    except OSError:
        try:
            # call (not Popen): dropbear daemonizes, call reaps the short-lived
            # foreground process so no zombie is left under the python service
            subprocess.call([DROPBEAR, "-R"])
            _log("hook: dropbear started")
        except OSError as e:
            _log("hook: dropbear failed: %s" % e)


try:
    _selfheal()
    _boot_extras()
except Exception as e:  # never break the DJI scratch service
    _log("hook: error: %r" % e)
