# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a file conversion host from a clean, pinned CPython checkout on Windows."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

PYTHON_REV = '2c2462afc5d978d31f3d073001fc202d269917ff'  # 3.12.16
ZLIB_REV = 'da607da739fa6047df13e66a2af6b8bec7c2a498'  # 1.3.2
MODULES = """
__future__ _collections_abc _compat_pickle _compression _py_abc _pydatetime _sitebuiltins
_weakrefset abc argparse ast base64 bisect codecs collections/__init__ collections/abc
colorsys contextlib contextvars copy copyreg dataclasses datetime dis enum fnmatch
functools genericpath gettext hashlib heapq inspect io ipaddress json/__init__ json/decoder
json/encoder json/scanner keyword linecache locale ntpath opcode operator os pathlib pickle
posixpath random re/__init__ re/_casefix re/_compiler re/_constants re/_parser reprlib
runpy shutil signal stat string struct tempfile textwrap threading token tokenize traceback
types typing urllib/__init__ urllib/parse uuid warnings wave weakref
importlib/__init__ importlib/_abc importlib/_bootstrap importlib/_bootstrap_external
importlib/machinery importlib/util encodings/__init__ encodings/aliases encodings/ascii
encodings/latin_1 encodings/mbcs encodings/cp1252 encodings/unicode_escape
encodings/utf_8 encodings/utf_8_sig encodings/utf_16 encodings/utf_16_le encodings/utf_16_be
""".split()
FILES = tuple('Lib/' + name + '.py' for name in MODULES) + ('LICENSE-python.txt', 'LICENSE-zlib.txt')


def profile(src):
    """Remove unused modules at source. Keep chmod's signature for tempfile."""
    def change(relative, old, new):
        path = src / relative
        text = path.read_text('utf-8')
        if text.count(old) != 1:
            raise ValueError(f'Unexpected CPython sources in {relative}: {old}')
        path.write_text(text.replace(old, new), encoding='utf-8', newline='\n')

    for name, file in [('winreg', r'PC\winreg'), ('_winapi', r'Modules\_winapi'),
                       ('msvcrt', r'PC\msvcrtmodule')]:
        change('PCbuild/pythoncore.vcxproj', f'    <ClCompile Include="..\\{file}.c" />', '')
        change('PC/config.c', '    {"'+name+'", PyInit_'+name+'},', '')
    change('Lib/importlib/_bootstrap_external.py', '    import winreg\n', '')
    change('Lib/importlib/_bootstrap_external.py',
           '        try:\n            return winreg.OpenKey(winreg.HKEY_CURRENT_USER, key)\n'
           '        except OSError:\n            return winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key)',
           '        raise OSError("No registry access in the asset host")')
    change('Lib/shutil.py', "if sys.platform == 'win32':\n    import _winapi\nelse:\n    _winapi = None",
           '_winapi = None  # Use portable file operations only')
    change('PCbuild/pythoncore.vcxproj', '<AdditionalOptions>/Zm200',
           '<RuntimeLibrary>MultiThreaded</RuntimeLibrary>\n      <AdditionalOptions>/Zm200')
    # The Windows signal wakeup API normally sends a byte over Winsock.
    # This synchronous converter has no event loop or wakeup socket. Omit
    # that Python API and retain the ordinary file-descriptor C implementation.
    signal = 'Modules/signalmodule.c'
    for first, after in [
        ('#ifdef MS_WINDOWS\nstatic int\nreport_wakeup_send_error(', 'static void\ntrip_signal('),
        ('#ifdef MS_WINDOWS\n        if (wakeup.use_send)', '        {\n            /* _Py_write_noraise()'),
        ('static PyObject*\nsignal_set_wakeup_fd(', '/* C API for the same, without all the error checking */'),
        ('    {"set_wakeup_fd", _PyCFunction_CAST(signal_set_wakeup_fd)', '\n'),
    ]:
        text = (src / signal).read_text('utf-8')
        start = text.index(first)
        change(signal, text[start:text.index(after, start)], '')
    change(signal, '#  include "socketmodule.h"   /* needed for SOCKET_T */', '#  include <windows.h>')
    change('PCbuild/pythoncore.vcxproj', 'version.lib;ws2_32.lib;pathcch.lib;', 'version.lib;pathcch.lib;')
    posix = 'Modules/posixmodule.c'
    change(posix, '#define HAVE_KILL', '/* No process signalling in the asset host. */')
    change(posix, '#ifdef MS_WINDOWS\n/* Grab ShellExecute', '#if 0\n/* Grab ShellExecute')
    change('Modules/clinic/posixmodule.c.h', '#if defined(MS_WINDOWS)\n\nPyDoc_STRVAR(os_startfile__doc__',
           '#if 0\n\nPyDoc_STRVAR(os_startfile__doc__')
    change(posix, '#    define HAVE_SPAWNV     1\n#    define HAVE_EXECV      1\n'
           '#    define HAVE_WSPAWNV    1\n#    define HAVE_WEXECV     1\n#    define HAVE_SYSTEM     1',
           '/* No program launch APIs. Audio is rendered in-process. */')
    text = (src / posix).read_text('utf-8')
    start = text.index('\n{', text.index('\nos_chmod_impl('))
    stop = text.index('\n}', start) + 2
    change(posix, text[start:stop], '\n{\n    PyErr_SetString(PyExc_NotImplementedError, '
           '"File permission changes are unsupported by the asset host");\n    return NULL;\n}')


def build(src, zlib, out, msbuild):
    for path, rev in ((src, PYTHON_REV), (zlib, ZLIB_REV)):
        actual = subprocess.check_output(['git', '-C', path, 'rev-parse', 'HEAD'], text=True).strip()
        if actual != rev:
            raise ValueError(f'Expected {rev} at {path}')
        subprocess.run(['git', '-C', path, 'diff', '--exit-code', 'HEAD'], check=True)
    for name in MODULES:
        if not (src / 'Lib' / (name + '.py')).is_file():
            raise ValueError(name)
    opts = ['/m:2', '/v:minimal', '/p:Configuration=Release', '/p:Platform=x64',
            '/p:KillPython=false', '/p:PythonForBuild=' + sys.executable,
            '/p:zlibDir=' + zlib.as_posix() + '/']
    profile(src)
    # CPython 3.12 predates Visual Studio 18. Its default fallback is v140.
    if subprocess.check_output([msbuild, '-version', '-nologo'], text=True).strip().startswith('18.'):
        opts.append('/p:PlatformToolset=v145')
    # Use upstream's build-only bootstrap to produce CPython's core frozen modules.
    subprocess.run([msbuild, src/'PCbuild/_freeze_module.vcxproj', *opts], check=True)
    subprocess.run([msbuild, src/'PCbuild/pythoncore.vcxproj', *opts], check=True)
    builddir = out.parent / 'build-asset-host'
    subprocess.run(['cmake', '-S', Path(__file__).parent/'audio_bake', '-B', builddir, '-A', 'x64',
                    '-DSPACE_CPYTHON=' + src.as_posix()], check=True)
    subprocess.run(['cmake', '--build', builddir, '--config', 'Release', '--parallel', '2'], check=True)
    out.mkdir(parents=True)
    shutil.copyfile(builddir/'Release/space-voyages-assets.exe', out/'space-voyages-assets.exe')
    shutil.copyfile(src/'PCbuild/amd64/python312.dll', out/'python312.dll')
    shutil.copyfile(src/'LICENSE', out/'LICENSE-python.txt')
    shutil.copyfile(zlib/'LICENSE', out/'LICENSE-zlib.txt')
    for name in MODULES:
        relative = 'Lib/' + name + '.py'
        (out/relative).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src/relative, out/relative)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('python', 'zlib', 'out', 'msbuild'):
        parser.add_argument('--' + key, type=Path, required=True)
    args = parser.parse_args()
    build(args.python.resolve(), args.zlib.resolve(), args.out.resolve(), args.msbuild)
