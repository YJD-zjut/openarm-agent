"""Use the existing Humble ABI. Alternative prefix is for this simulation only."""
import os
from pathlib import Path
import subprocess


def prefix():
    return Path(os.getenv('EVORUA_HUMBLE_ROOT','/opt/ros/humble')).resolve(strict=True)


def version(name):
    if 'EVORUA_HUMBLE_ROOT' not in os.environ:
        return subprocess.check_output(['dpkg-query','-W',name],text=True).strip()
    # A private extraction of authenticated apt packages (no dpkg registration).
    # Do not attribute versions from the host or from the package filename.
    root=prefix()
    from .upstream import sha
    deb,version,h,libhash={
        'ros-humble-ompl':('ompl','1.7.0-4jammy.20260226.011457',
            '60896765db24e9488873f24bbe76a43e8c5700292519a458517c853a4c51c7d0',
            '25e9cbdc7c1c3b1e7c56221e954e72c4f5cb96e6c45253631773655cac71499e'),
        'ros-humble-ruckig':('ruckig','0.9.2-1jammy.20260226.012139',
            'bb5d1b1c175886d989aaf806b6002004fa2e422656ee84d8653aa52c08effdcc',
            'd9bc5d47ef9763ebedd80ec99ecd902e4e527148e884c28b0e3352982d6db3e4')}[name]
    archive=root.parents[3]/f'{name}_{version}_amd64.deb'
    if sha(archive)!=h or sha(root/'lib/x86_64-linux-gnu'/('lib'+deb+'.so'))!=libhash:
        raise ValueError('unexpected apt artifact or runtime')
    return name+'\t'+version
