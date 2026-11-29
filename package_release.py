"""Build the portable ZIP, including source and redistribution license texts."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import zipfile

from waveform_support import APP_VERSION, EXE_NAME, add_local_dependencies


def main():
    add_local_dependencies()
    root = Path(__file__).resolve().parent
    exe = root / EXE_NAME
    from PyInstaller.archive.readers import CArchiveReader
    contents = CArchiveReader(exe).toc
    if any(Path(name).name.casefold() == 'icuuc.dll' for name in contents):
        raise RuntimeError('A third-party ICU library was bundled; Qt must use Windows native ICU.')
    archive = root / f'示波器黄色替换_v{APP_VERSION}_便携版.zip'
    source_files = sorted({p for pattern in ('*.py', '*.ps1', '*.bat', '*.md', 'requirements*.txt',
                                            'LICENSE', '.gitignore', '.gitattributes') for p in root.glob(pattern)})
    versions = {name: importlib.metadata.version(name) for name in
                ('Pillow', 'numpy', 'pillow-heif', 'PySide6-Essentials', 'shiboken6', 'pyinstaller')}
    manifest = {'application': exe.name, 'version': APP_VERSION, 'sha256': hashlib.sha256(exe.read_bytes()).hexdigest(),
                'python': sys.version, 'dependencies': versions}
    source_zip = root / f'示波器黄色替换_v{APP_VERSION}_源码.zip'
    with zipfile.ZipFile(source_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as package:
        for path in source_files:
            package.write(path, '源码/' + path.name)
        for path in sorted((root / 'tests').glob('*.py')):
            package.write(path, '源码/tests/' + path.name)
        package.writestr('源码/版本信息.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    with zipfile.ZipFile(source_zip) as package:
        assert package.testzip() is None
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as package:
        package.write(exe, exe.name)
        package.write(root / '使用说明.md', '使用说明.md')
        package.write(root / 'LICENSE', 'LICENSE')
        package.write(root / 'THIRD_PARTY_NOTICES.md', 'THIRD_PARTY_NOTICES.md')
        package.write(source_zip, source_zip.name)
        if (root / '验证结果.json').is_file():
            package.write(root / '验证结果.json', '验证结果.json')
        for name in ('Pillow', 'numpy', 'pillow-heif', 'PySide6-Essentials', 'shiboken6', 'pyinstaller'):
            distribution = importlib.metadata.distribution(name)
            versions[name] = distribution.version
            for relative in distribution.files or ():
                text = str(relative).lower()
                if ('license' in text or 'copying' in text or 'notice' in text) and not text.endswith(('.pyc', '.pyd', '.dll')):
                    source = Path(distribution.locate_file(relative))
                    if source.is_file():
                        package.write(source, '第三方许可/' + name + '/' + str(relative).replace('\\', '/'))
        python_license = Path(sys.base_prefix) / 'LICENSE.txt'
        if python_license.is_file():
            package.write(python_license, '第三方许可/Python/LICENSE.txt')
        digest = hashlib.sha256(exe.read_bytes()).hexdigest()
        package.writestr('版本信息.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    # Re-open the ZIP so truncation and executable mismatch cannot go unnoticed.
    with zipfile.ZipFile(archive) as package:
        assert package.testzip() is None
        assert hashlib.sha256(package.read(exe.name)).hexdigest() == hashlib.sha256(exe.read_bytes()).hexdigest()
    print(json.dumps({'archive': str(archive), 'exe_bytes': exe.stat().st_size, 'zip_bytes': archive.stat().st_size}, ensure_ascii=False))


if __name__ == '__main__':
    main()
