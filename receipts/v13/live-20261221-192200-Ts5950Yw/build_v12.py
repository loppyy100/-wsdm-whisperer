"""Import-compatible constants for the unchanged v1.2 guard. No build operations."""
from pathlib import Path
import datetime as dt, json, os, shutil, subprocess as sp, tempfile, shlex
from tools.package import sources, inspect, ROOT, BUILD, digest, read, write
out=Path(__file__).resolve().parent
name="loop-whisperer:v1.3"
method="algorithms/methods/whisperer_v13.py"
official="agentic-official:cpu"
def now(): return dt.datetime.now().astimezone().isoformat(timespec="seconds")
def image(tag):
    return json.loads(sp.check_output(["docker","image","inspect",tag]))[0]
