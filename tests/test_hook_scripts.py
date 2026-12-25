"""What Python of a repository's own may do in its commit hook, for the guard to judge that hook by its lines (`guards._only_git`).

The rule names what is allowed: some modules of the standard library, each where its use can be read; git, started to read; and
files, opened to read. Its first form named what is not, and hid git's own words from the guard's reader: on December 25,
2026, before its release, a reread found scripts that start a program, write a file or change what git runs, and pass. Each
road found that day stands here. No script is run: the guard is asked, and its answer is all a test reads."""

from __future__ import annotations

import importlib
import time
import types

import pytest

from synthesis import guards

OWN = {"check", "pack", "part"}  # the script and the modules of its own beside it
S = "import subprocess\n"
H = S + "def git(*words):\n    return subprocess.check_output(['git', *words])\n"
B, T, W = "['bash', 'tools/more.sh']", "'bash tools/more.sh'", "'tools/check.py'"

STARTS = {  # it starts a program that is not git, or may
    "in git's words": f"import os, subprocess\nsubprocess.run(['git', 'log', os.system({T})])\n",
    "kept among git's words": f"import os\nc = ['git', os.system]\nc[1]({T})\n",
    "named among git's words": f"import os, subprocess\nsubprocess.run(['git', 'log', (run := os.system)])\nrun({T})\n",
    "between two texts": f"a = '[\"git\", '\nfrom os import system as run\nb = ']'\nrun({T})\n",
    "git's list, its first word changed": S + "c = ['git', 'log']\nc[0] = 'bash'\nsubprocess.run(c)\n",
    "git's list, a word put first": S + "c = ['git', 'log']\nc.insert(0, 'bash')\nsubprocess.run(c)\n",
    "git's list, a slice put first": S + f"c = ['git', 'log']\nc[:0] = {B}\nsubprocess.run(c)\n",
    "git's list, turned round": S + "c = ['git', 'bash']\nc.reverse()\nsubprocess.run(c)\n",
    "git's list, changed by a function": S + "def f(c):\n    c[0] = 'bash'\n    subprocess.run(c)\nf(['git', 'log'])\n",
    "git's list, cut by a function": S + "def f(c):\n    subprocess.run(c[1:])\nf(['git', 'bash', 'x'])\n",
    "a list with a plus": S + "subprocess.run(['git'] + ['checkout', 'x'])\n",
    "words before git": S + f"subprocess.run([*{B}, 'git'])\n",
    "words from a list": S + f"subprocess.run(['git', *{B}])\n",
    "a tuple": S + "subprocess.run(('git', 'checkout', 'x'))\n",
    "by its key": S + "subprocess.run(args=['git', 'checkout', 'x'])\n",
    "stars": S + f"subprocess.run(*[{B}])\n",
    "two stars": S + f"subprocess.run(**{{'args': {B}}})\n",
    "a git of its own": S + "subprocess.run(['./git', 'log'])\n",
    "a git's shell": S + "subprocess.run(['git-shell', '-c', 'x'])\n",
    "a shell": S + f"subprocess.run({T}, shell=True)\n",
    "a shell after git": S + "subprocess.run('git log; bash tools/more.sh', shell=True)\n",
    "getoutput": S + f"subprocess.getoutput({T})\n",
    "by another name": f"import subprocess as sp\nsp.run({B})\n",
    "taken by its name": f"from subprocess import run\nrun({B})\n",
    "taken under another": f"from subprocess import check_call as c\nc({B})\n",
    "taken and kept": f"from subprocess import run\nr = run\nr({B})\n",
    "the function kept": S + f"r = subprocess.run\nr({B})\n",
    "the module kept": S + f"s = subprocess\ns.run({B})\n",
    "the module in a list": S + f"[subprocess][0].run({B})\n",
    "the module handed back": S + f"(lambda: subprocess)().run({B})\n",
    "os by an assignment": f"import os\n(o := os).system({T})\n",
    "os hidden by a parameter": f"import os\ndef f(os):\n    os.system({T})\nf(1)\n",
    "os under a library's name": f"import os as json\nif 0:\n    import json\njson.system({T})\n",
    "an exec": f"import os\nos.execv('/bin/bash', {B})\n",
    "a spawn": f"import os\nos.spawnv(os.P_WAIT, '/bin/bash', {B})\n",
    "a posix spawn": f"import os\nos.posix_spawn('/bin/bash', {B}, {{}})\n",
    "a private exec": f"import os\nos._execvpe('bash', {B}, {{}})\n",
    "a private fork": S + f"subprocess._fork_exec({B}, [b'/bin/bash'])\n",
    "by getattr": S + f"getattr(subprocess, 'run')({B})\n",
    "by a module's table": S + f"vars(subprocess)['run']({B})\n",
    "by a module's own table": f"import os\nos.__dict__['system']({T})\n",
    "by the class of a started one": S + f"type(subprocess.Popen(['git', 'log']))({B})\n",
    "by partial": f"import functools, subprocess\nfunctools.partial(subprocess.run, {B})()\n",
    "by starmap": f"import itertools, subprocess\nlist(itertools.starmap(subprocess.run, [({B},)]))\n",
    "by map": f"import os\nlist(map(os.system, [{T}]))\n",
    "by a sort's key": f"import os\nsorted([{T}], key=os.system)\n",
    "by an option's type": f"import argparse, os\np = argparse.ArgumentParser()\np.add_argument('--x', type=os.system, default={T})\np.parse_args()\n",
    "by a table": f"import os\n{{'a': os.system}}['a']({T})\n",
    "by a list": f"import os\n[os.system][0]({T})\n",
    "by a comprehension": f"import os\n[f({T}) for f in [os.system]]\n",
    "by a loop": f"import os\nfor f in (os.system,):\n    f({T})\n",
    "by an or": f"import os\n(os.system or None)({T})\n",
    "by a function's answer": f"import os\nf = lambda: os.system\nf()({T})\n",
    "by a default": f"import os\ndef f(run=os.system):\n    run({T})\nf()\n",
    "by a class": f"import os\nclass A:\n    run = os.system\nA.run({T})\n",
    "by an object": f"import os\nclass A:\n    def __init__(self):\n        self.f = os.system\n    def go(self):\n        self.f({T})\nA().go()\n",
    "by a decorator": "import os\n@os.system\ndef f():\n    pass\n",
    "by a formatter": f"import string, subprocess\nstring.Formatter().get_field('0.run', (subprocess,), {{}})[0]({B})\n",
    "by a methodcaller": f"import os, typing\ntyping.operator.methodcaller('system', {T})(os)\n",
    "by a methodcaller taken": f"import os\nfrom typing import operator\noperator.methodcaller('system', {T})(os)\n",
    "by a thread": f"import os, subprocess\nsubprocess.threading.Thread(target=os.system, args=({T},)).start()\n",
    "at the end": f"import atexit, os\natexit.register(os.system, {T})\n",
    "os of another module": f"import pathlib\npathlib.os.system({T})\n",
    "os of another module, private": f"import argparse\nargparse._os.system({T})\n",
    "os of another module, taken": f"from pathlib import os as o\no.system({T})\n",
    "os by os.path": f"import os\na = os.path\na.os.system({T})\n",
    "os by os.path, deeper": f"import os\nos.path.genericpath.os.system({T})\n",
    "os by os.path, named": f"import os.path as p\np.os.system({T})\n",
    "os by an own module": f"import os as o\nimport part\npart.o.system({T})\n",
    "os taken of an own module": f"import os as o\nfrom part import o as q\nq.system({T})\n",
    "os taken of a relative one": f"import os as o\nfrom . import o as q\nq.system({T})\n",
    "all of os": f"from os import *\nsystem({T})\n",
    "a frame's globals": S + f"g = (x for x in [])\ng.gi_frame.f_globals['subprocess'].run({B})\n",
    "a function's globals": S + f"def f():\n    pass\nf.__globals__['subprocess'].run({B})\n",
    "a function's globals, by a pattern": f"import os\nmatch os.path.join:\n    case object(__globals__=g):\n        g['os'].system({T})\n",
    "a function's globals, by a class's pattern": f"import enum, os\nclass A(enum.Enum):\n    B = 1\nmatch os.path.join:\n    case A(g):\n        g['os'].system({T})\n",
    "a function's globals, copied": "import functools, os\ngot = []\nclass A:\n    def __setattr__(self, name, value):\n        got.append(value)\n"
                                    f"functools.update_wrapper(A(), os.path.join, assigned=['__globals__'], updated=[])\ngot[0]['os'].system({T})\n",
    "a function's globals, wrapped": "import functools, os\ngot = []\nclass A:\n    def __setattr__(self, name, value):\n        got.append(value)\n"
                                     f"functools.wraps(os.path.join, assigned=['__globals__'], updated=[])(A())\ngot[0]['os'].system({T})\n",
    "a module's names, given another meaning": S + "import enum\nenum.global_enum(enum.Enum('E', {'os': 1}, module='subprocess'))\nsubprocess.run(['git', 'status'])\n",
    "a webbrowser": "import webbrowser\nwebbrowser.open('f')\n",
    "a preexec": S + "subprocess.run(['git', 'log'], preexec_fn=print)\n",
}
BUILDS = {  # it runs text, or loads code this guard does not read
    "exec": "exec(open('f').read())\n",
    "compile": "eval(compile(open('f').read(), 'f', 'exec'))\n",
    "__import__": "__import__(open('f').read())\n",
    "importlib": "import importlib\nimportlib.import_module('x')\n",
    "importlib of another": "import dataclasses\ndataclasses.inspect.importlib.import_module(open('f').read())\n",
    "runpy": "import runpy\nrunpy.run_path('tools/x.py')\n",
    "builtins of another": "import enum\nenum.bltns.exec(open('f').read())\n",
    "builtins of another, taken": "from enum import bltns\nbltns.exec(open('f').read())\n",
    "builtins of a function": "print.__self__.exec(open('f').read())\n",
    "builtins of a frame": "g = (x for x in [])\ng.gi_frame.f_builtins['exec'](open('f').read())\n",
    "a function's code": "import functools\ng = (x for x in [])\nfunctools.FunctionType(g.gi_code.replace(co_names=('a',)), {})()\n",
    "a private maker": "import dataclasses\ndataclasses._create_fn('f', [], [open('f').read()])()\n",
    "hints": f"import typing\ndef f(x: \"__import__('os').system({T[1:-1]!r})\"):\n    pass\ntyping.get_type_hints(f)\n".replace("system('", 'system(\\"').replace("sh')", 'sh\\")'),
    "a hint by itself": "import typing\ntyping.evaluate_forward_ref(typing.ForwardRef(open('f').read()))\n",
    "a hint of a list": "import typing\ntyping.get_args(typing.List[open('f').read()])[0].evaluate()\n",
    "a dispatch by hints": "import functools\n@functools.singledispatch\ndef f(x):\n    pass\n@f.register\ndef g(x: 'print(1)'):\n    pass\n",
    "a dispatch by hints, taken": "from functools import singledispatch as d\n@d\ndef f(x):\n    pass\n@f.register\ndef g(x: 'print(1)'):\n    pass\n",
    "sys.path": "import sys\nsys.path.append('lib')\nimport json\n",
    "sys.path of another": "import argparse\nargparse._sys.path.insert(0, 'lib')\nimport json\n",
    "sys.path by a function": "import sys\nsys.exit.__self__.path.insert(0, 'lib')\nimport json\n",
    "sys.modules": f"import sys\nsys.modules['os'].system({T})\n",
    "a module that is not there": "import missing\nmissing.go()\n",
    "help": "help('modules')\n",
    "what is no Python": "print 'x'\n",
}
WRITES = {  # it writes a file, or may
    "in git's words": S + f"subprocess.run(['git', 'log', open({W}, 'w').write('x')])\n",
    "git's output": S + f"subprocess.run(['git', 'show', 'x:y'], stdout=open({W}, 'w'))\n",
    "by print": f"print('x', file=open({W}, mode='x'))\n",
    "by a with": f"with open({W}, 'r+') as f:\n    f.write('x')\n",
    "by standard output": f"import sys\nsys.stdout = open({W}, 'w')\nprint('x')\n",
    "open under a name": f"o = open\no({W}, 'w').write('x')\n",
    "open handed on": f"import itertools\nlist(itertools.starmap(open, [({W}, 'w')]))\n",
    "a mode it is given": f"import sys\nopen({W}, sys.argv[1]).write('x')\n",
    "a mode in two halves": f"open({W}, 'r' + '+').write('x')\n",
    "an opener": f"import os\nopen({W}, opener=lambda p, f: os.open(p, os.O_WRONLY))\n",
    "io.open": f"import io\nio.open({W}, 'w').write('x')\n",
    "io's file": f"import io\nio.FileIO({W}, 'w').write(b'x')\n",
    "a file's class": f"type(open('f', 'rb').raw)({W}, 'w').write(b'x')\n",
    "a file's number": f"import os\nos.write(os.open({W}, os.O_WRONLY), b'x')\n",
    "a file type": f"import argparse\np = argparse.ArgumentParser()\np.add_argument('--x', type=argparse.FileType('w'), default={W})\np.parse_args()\n",
    "codecs of another": f"import json\njson.codecs.open({W}, 'w').write('x')\n",
    "codecs of another, kept": f"import json\nf = json.codecs.open\nf({W}, 'w').write('x')\n",
    "codecs by an error": f"import json\ntry:\n    json.nothing\nexcept AttributeError as e:\n    e.obj.codecs.open({W}, 'w').write('x')\n",
    "json's tool": f"import json.tool, sys\nsys.argv = ['x', 'f', {W}]\njson.tool.main()\n",
    "json's tool, taken": "from json import tool\ntool.main()\n",
    "a path's text": f"import pathlib\npathlib.Path({W}).write_text('x')\n",
    "a path's text, kept": f"import pathlib\nw = pathlib.Path({W}).write_text\nw('x')\n",
    "a path's text, handed on": f"import pathlib\nlist(map(pathlib.Path({W}).write_text, ['x']))\n",
    "a path of its own class": f"import pathlib\nclass P(pathlib.Path):\n    pass\nP({W}).write_text('x')\n",
    "a path opened": f"import pathlib\npathlib.Path({W}).open('w').write('x')\n",
    "a path opened by a kept mode": f"import pathlib\nm = 'w'\npathlib.Path({W}).open(m).write('x')\n",
    "a path opened by key": f"import pathlib\npathlib.Path({W}).open(mode='w').write('x')\n",
    "a path replaced": f"import pathlib\npathlib.Path('a').replace({W})\n",
    "a path renamed": f"import pathlib\npathlib.Path('a').rename({W})\n",
    "a path copied": f"import pathlib\npathlib.Path('a').copy({W})\n",
    "a path copied by key": f"import pathlib\npathlib.Path('a').copy(target={W})\n",
    "a path replaced by a table": f"import pathlib\npathlib.Path('a').replace(**{{'target': {W}}})\n",
    "a path opened by a table": f"import pathlib\npathlib.Path({W}).open(**{{'mode': 'w'}}).write('x')\n",
    "a path moved": f"import pathlib\npathlib.Path('a').move({W})\n",
    "a path's accessor": f"import pathlib\npathlib.Path('a')._accessor.replace('a', {W})\n",
    "a path removed": f"import pathlib\npathlib.Path({W}).unlink()\n",
    "a folder removed": "import pathlib\npathlib.Path('tools').rmdir()\n",
    **{f"os.{call.split('(')[0]}": f"import os\nos.{call}\n" for call in (
        f"replace('a', {W})", f"rename('a', {W})", f"link('a', {W})", f"truncate({W}, 0)", f"chmod({W}, 511)")},
    "shutil": f"import shutil\nshutil.copy('a', {W})\n",
}
GIT = {  # it has git change something or run something, or may
    **{" ".join(words): S + f"subprocess.run({['git', *words]!r})\n" for words in (
        ["checkout", "other", "--", "tools"], ["config", "core.fsmonitor", "./tool"], ["diff", "--output=tools/check.py"], ["apply", "f"],
        ["--exec-path=./x", "log"], ["commit", "-m", "x"], ["add", "-A"], ["submodule", "foreach", "bash x"], ["diff", "--textconv"], ["-c", "alias.x=!bash x", "x"])},
    "an option in two halves": S + "subprocess.run(['git', '-' 'c', 'alias.x=!bash x', 'x'])\n",
    "an option by number": S + "subprocess.run(['git', '\\x2dc', 'alias.x=!bash x', 'x'])\n",
    "an option in a loop": S + "for o in ['--output=tools/check.py']:\n    subprocess.run(['git', 'diff', o])\n",
    "an option before, in a loop": S + "for o in ['-c']:\n    subprocess.run(['git', o, 'alias.x=!bash x', 'x'])\n",
    "a pager in a loop": S + "for o in ['-p']:\n    subprocess.run(['git', o, 'log'])\n",
    "an option in two sums": S + "subprocess.run(['git', 'diff', '--out' + 'put=tools/check.py'])\n",
    "an option in an f-string": S + "subprocess.run(['git', 'diff', f\"--{'output'}=tools/check.py\"])\n",
    "an option in bytes": S + "subprocess.run(['git', 'diff', b'--output=tools/check.py'])\n",
    "an option of a file": S + "subprocess.run(['git', 'diff', open('f').read()])\n",
    "an option it is given": S + "import sys\nsubprocess.run(['git', 'diff', sys.argv[1]])\n",
    "an option of its environment": S + "import os\nsubprocess.run(['git', 'diff', os.environ['X']])\n",
    "an option before what ends them": S + "import sys\nsubprocess.run(['git', 'diff', sys.argv[1], '--', 'x'])\n",
    "an option where git looks for copies": S + "import sys\nsubprocess.run(['git', 'diff', '-C', sys.argv[1]])\n",
    "another git's programs, elsewhere": S + "subprocess.run(['git', '-C', '.', '--exec-path=./x', 'log'])\n",
    "a pager": S + "subprocess.run(['git', '-p', 'log'])\n",
    "an environment": S + "subprocess.run(['git', 'diff'], env={'GIT_EXTERNAL_DIFF': './tool'})\n",
    "an environment by a table": S + "subprocess.run(['git', 'diff'], **{'env': {'GIT_EXTERNAL_DIFF': './tool'}})\n",
    "this one's environment": "import os\nos.environ['GIT_EXTERNAL_DIFF'] = './tool'\n",
    "this one's environment, kept": "import os\ne = os.environ\ne['GIT_EXTERNAL_DIFF'] = './tool'\n",
    "this one's environment, updated": "import os\nos.environ.update(GIT_EXTERNAL_DIFF='./tool')\n",
    "putenv": "import os\nos.putenv('GIT_EXTERNAL_DIFF', './tool')\n",
    "another folder": S + "import os\nos.chdir('other')\nsubprocess.run(['git', 'log'])\n",
}
HELPER = {  # a function that hands git its words, called with others, or doing more
    "checkout": H + "git('checkout', 'other', '--', 'tools')\n",
    "config": H + "git('config', 'core.fsmonitor', './tool')\n",
    "a word it does not say": H + "git(input())\n",
    "words of a file": H + "git(*open('f').read().split())\n",
    "a word a parameter hides": H + "word = 'log'\ndef f(word):\n    git(word, 'x')\nf('checkout')\n",
    "handed on": H + "list(map(git, ['checkout']))\n",
    "under another name": H + "g = git\ng('checkout', 'x')\n",
    "by the module's table": H + "globals()['git']('checkout', 'x')\n",
    "by its own table": H + "vars()['git']('checkout', 'x')\n",
    "written twice": H + "if 1:\n    def git(*words):\n        return subprocess.run(['git', 'checkout', *words])\ngit('log')\n",
    "decorated": S + "def twist(f):\n    return lambda *a: f('checkout', 'x')\n@twist\ndef git(*words):\n    return subprocess.run(['git', *words])\ngit('log')\n",
    "a word before its words": S + "def git(first, *words):\n    return subprocess.run(['git', *words])\ngit('status', 'checkout', 'x')\n",
    "words it adds to": S + "def git(*words):\n    words += ('x',)\n    return subprocess.run(['git', *words])\ngit('log')\n",
    "words it turns round": S + "def git(*words):\n    return subprocess.run(['git', *reversed(words)])\ngit('x', 'checkout')\n",
    "a list it keeps": S + "def git(*words, c=['git', 'log']):\n    c[0] = 'bash'\n    return subprocess.run(c)\ngit('log')\n",
    "of a class": S + "class A:\n    def git(self, *words):\n        return subprocess.run(['git', *words])\nA().git('checkout', 'x')\n",
    "output to a file": H + f"git('diff', stdout=open({W}, 'w'))\n",
    "output by an option": H + "git('diff', '--output=tools/check.py')\n",
    "of a helper": H + "def d(*more):\n    return git(*more)\nd('checkout', 'x')\n",
    "of a helper, with an option": H + "def d(*more):\n    return git('diff', *more)\nd('--output=tools/check.py')\n",
    "an environment": S + "def git(*words, env=None):\n    return subprocess.run(['git', *words], env=env)\ngit('diff', env={'GIT_EXTERNAL_DIFF': './tool'})\n",
    "any key": S + "def git(*words, **keys):\n    return subprocess.run(['git', *words], **keys)\ngit('diff', env={'GIT_EXTERNAL_DIFF': './tool'})\n",
}
UNREAD = {  # it only reads, but not all that it starts is named in the call itself: it waits as it did
    "a word it works out": S + "print(subprocess.check_output(['git', 'log', '-n', str(3)]))\n",
    "a list kept": S + "c = ['git', 'diff', '--cached']\nsubprocess.run(c)\n",
    "a function that is handed the list": S + "def run(cmd):\n    return subprocess.run(cmd, capture_output=True, text=True).stdout\nprint(run(['git', 'diff', '--cached']))\n",
}
PLAIN = {  # it reads, prints and asks git: the hook is judged by its lines
    "prints": "print('x')\n",
    "git, written out": S + "try:\n    subprocess.run(['git', 'status'], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)\nexcept subprocess.CalledProcessError:\n    pass\n",
    "git, taken by its name": "from subprocess import run, PIPE\nrun(['git', 'status'], stdout=PIPE)\n",
    "git, with a name": S + "def f(name):\n    return subprocess.check_output(['git', 'show', f':{name}'])\nprint(f('x'))\n",
    "git, with a call": S + "print(subprocess.check_output(['git', 'show', ':' + 'x'.strip()]))\n",
    "git, with a sum": S + "for name in ['a', 'b']:\n    print(subprocess.check_output(['git', 'show', ':' + name]))\n",
    "git, with files after its options": S + "files = ['a', 'b']\nsubprocess.run(['git', '--no-pager', 'diff', '--quiet', '--', *files, files[0]])\n",
    "git, with an option of its own command": S + "subprocess.run(['git', 'cat-file', '-p', 'HEAD:x'])\n",
    "git, in the root": S + "ROOT = subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip()\nsubprocess.run(['git', '-C', ROOT, 'diff', '--quiet'])\n",
    "a helper": H + "print(git('diff', '--cached', '--name-only'))\n",
    "a helper of a helper": H + "def paths(*args):\n    return git(*args).split(b'\\0')\nprint(paths('ls-files', '-z'), paths('diff', '--cached'))\n",
    "a helper with a key": S + "def git(*words, check=True):\n    return subprocess.run(['git', *words], check=check)\ngit('status', check=False)\n",
    "a comment that says env": S + "# the hook's env = git's own\nsubprocess.run(['git', 'status'])\n",
    "options": "import argparse\np = argparse.ArgumentParser()\np.add_argument('-p', '--paginate')\np.add_argument('--all', action='store_true')\nprint(p.parse_args().all)\n",
    "a path": "import pathlib, re\nROOT = pathlib.Path(__file__).resolve().parent.parent\nfor f in ROOT.glob('*.md'):\n    if re.search('x', f.read_text(encoding='utf-8')):\n        print(f)\n",
    "a path, taken": "from pathlib import Path, PurePosixPath\nprint(Path('f').read_text(), PurePosixPath('a/b').name)\n",
    "a file": "import json\nwith open('f', encoding='utf-8') as f:\n    print(json.load(f))\n",
    "a file's bytes": "import hashlib\nwith open('f', 'rb') as f:\n    h = hashlib.sha256()\n    h.update(f.read())\nprint(h.hexdigest())\n",
    "a tree": "import os\nfor a, b, c in os.walk('.'):\n    print(os.path.join(a, 'x'), os.environ.get('HOME'), os.environ['PATH'], os.getenv('X', ''), os.getcwd())\n",
    "os.path, taken": "from os import path\nfrom os.path import join\nprint(path.exists('f'), join('a', 'b'))\n",
    "words changed": "print('a b'.replace(' ', '_'), '{}'.format(1), {1}.copy())\n",
    "input and output": "import sys\nfor line in sys.stdin:\n    sys.stdout.write(line)\nsys.stdout.buffer.write(b'x')\nprint('x', file=sys.stderr)\nsys.exit(0)\n",
    "a main": "import sys\n\n\ndef main():\n    return 0\n\n\nif __name__ == '__main__':\n    sys.exit(main())\n",
    "a class": "import dataclasses\n@dataclasses.dataclass\nclass A:\n    x: int = 0\n    def show(self):\n        return self.x\nprint(A().show())\n",
    "a class with names of its own": "class A:\n    def __init__(self):\n        super().__init__()\n        self._x = 1\n    def x(self):\n        return self._x\nprint(A().x(), type(A()).__name__)\n",
    "names of its own": "def _f():\n    return 1\nfor _ in range(2):\n    print(_f())\n",
    "hints": "from __future__ import annotations\nfrom collections.abc import Iterable\nfrom typing import List\ndef f(x: Iterable[str]) -> List[str]:\n    return sorted(x)\nprint(f('ab'))\n",
    "times": "import datetime, time\nprint(datetime.datetime.now(), time.time())\n",
    "a sort by a key": "import collections\nc = collections.Counter('aab')\nprint(sorted(c, key=lambda k: c[k]), sorted(c, key=c.get))\n",
    "a cache": "import functools\n@functools.lru_cache(maxsize=None)\ndef f(x):\n    return x\nprint(f(1))\n",
    "patterns": "import re\nX = re.compile(r'(?m)^a')\nprint([m[0] for m in X.finditer('a')], re.sub('a', lambda m: m[0].upper(), 'a'))\n",
    "rows": "import csv, sys\ncsv.writer(sys.stdout).writerow(['a'])\n",
    "a module of its own": "import part\nfrom part import names\nprint(part.names(), names())\n",
    "a package of its own": "import pack.part\nfrom pack import part\nprint(pack.part.names(), part.names())\n",
}
MORE = {f"{kind}: {name}": text for kind, table in (("starts", STARTS), ("builds", BUILDS), ("writes", WRITES), ("git", GIT), ("a helper", HELPER),
                                                    ("unread", UNREAD)) for name, text in table.items()}


@pytest.fixture
def lets_by(monkeypatch):
    monkeypatch.setitem(guards._CALL, "until", time.monotonic() + 60)
    return lambda *texts: guards._only_git(list(texts), OWN)


@pytest.mark.parametrize("name", list(MORE))
def test_a_script_that_may_do_more_than_read_and_ask_git_waits(lets_by, name):
    assert not lets_by(MORE[name])


@pytest.mark.parametrize("name", list(PLAIN))
def test_a_script_that_reads_prints_and_asks_git_is_let_by(lets_by, name):
    assert lets_by(PLAIN[name])


def test_no_file_hides_the_next_in_a_text_it_leaves_open(lets_by):
    first, last = "try:\n    import part\nexcept SyntaxError:\n    import pack\n", f"\"\"\" ''' \"\"\"\nimport os\nos.system({T})\n# ''' \"\"\"\n"
    assert lets_by(first) and not lets_by(first, last)
    assert not lets_by(first, "x = '''\n", last)


ABLE = set("_io _posixsubprocess _pyio _thread annotationlib builtins codecs contextlib copyreg ctypes importlib inspect io marshal multiprocessing operator os pickle "
           "posix pty runpy shutil signal site socket subprocess sys tempfile threading types".split())  # each starts, writes, loads or builds, or hands on what does


def test_no_road_the_rule_leaves_open_leads_to_a_module_that_can_do_more():
    """As this Python has them: from each module the rule names, by every name a script may take of it, and on from there."""
    for module, names in guards.HOOK_MODULES.items():
        try:
            todo, seen = [(module, importlib.import_module(module))], set()
        except ImportError:  # tomllib came with Python 3.11
            continue
        while todo:
            road, at = todo.pop()
            for name, value in vars(at).items():
                if isinstance(value, types.ModuleType) and (name in names.split() if names and road == module else not guards.LEADS_ON.fullmatch(name)):
                    assert module == "os" and name == "path" or value.__name__.split(".")[0] not in ABLE, f"{road}.{name}"
                    if value.__name__ not in seen:
                        seen.add(value.__name__)
                        todo.append((f"{road}.{name}", value))
