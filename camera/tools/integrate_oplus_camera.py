#!/usr/bin/env python3
"""Bake the originos-oplus-camera-ota-helper module output into the OS7 ROM tree (no KSU module).

module/system/<x>            -> system/system/<x>      (system.img)
module/system/system_ext/<x> -> system_ext/<x>         (system_ext.img)
module/system/vendor/<x>     -> vendor/<x>             (vendor.img)
module/system/odm/<x>        -> odm/<x>                (odm.img)

Replaced files are backed up first. New files and new directories get canned fs_config and
file_contexts entries, labelled the way the module's customize.sh/service.sh label them.
sepolicy.rule, system.prop and the boot script are handled separately (see round 12 README).
"""
import os, re, shutil, sys

ROOT = __import__('os').environ.get('TREE', '.')
CFG = ROOT + '/config'
BACKUP = __import__('os').environ.get('BACKUP_DIR', 'backup_oplus_camera')


def dest(rel):  # rel is relative to module/system
    part = rel.split('/', 1)[0]
    if part in ('system_ext', 'vendor', 'odm', 'product'):
        return part, rel                       # tree path == image path
    return 'system', 'system/system/' + rel   # system image root is system/system


def label(part, ipath, is_dir):
    if part in ('vendor', 'odm'):
        if '/etc/' in ipath + '/' and not ipath.endswith('/lib64'):
            return 'vendor_configs_file'
        if '/lib64' in ipath:
            return 'same_process_hal_file'
        return 'vendor_file'
    if not is_dir and ipath.endswith('.so') and re.match(r'^(system/system|system_ext)/lib64/', ipath):
        return 'system_lib_file'
    return 'system_file'


def fc_escape(p):
    return re.sub(r'([.+*?()\[\]{}^$|\\])', r'\\\1', p)


def main(module):
    src_root = os.path.join(module, 'system')
    entries = {}            # part -> list of (image_path, is_dir)
    replaced = new = 0
    for dp, dns, fns in os.walk(src_root):
        for name in sorted(dns) + sorted(fns):
            s = os.path.join(dp, name)
            rel = os.path.relpath(s, src_root)
            part, ipath = dest(rel)
            d = os.path.join(ROOT, ipath)
            is_dir = os.path.isdir(s)
            if is_dir:
                if not os.path.isdir(d):
                    os.makedirs(d)
                    entries.setdefault(part, []).append((ipath, True))
                continue
            if os.path.exists(d):
                if open(s, 'rb').read() != open(d, 'rb').read():
                    b = os.path.join(BACKUP, ipath)
                    os.makedirs(os.path.dirname(b), exist_ok=True)
                    if not os.path.exists(b):
                        shutil.copy2(d, b)
                    shutil.copyfile(s, d)
                    replaced += 1
            else:
                shutil.copyfile(s, d)
                os.chmod(d, 0o644)
                entries.setdefault(part, []).append((ipath, False))
                new += 1
    for part, items in entries.items():
        fsc, fcc = f'{CFG}/{part}_fs_config', f'{CFG}/{part}_file_contexts'
        have_fs = {l.split()[0] for l in open(fsc) if l.strip()}
        have_fc = {l.split()[0] for l in open(fcc) if l.strip()}
        add_fs, add_fc = [], []
        for ipath, is_dir in items:
            if ipath not in have_fs:
                add_fs.append(f'{ipath} 0 0 {"0755" if is_dir else "0644"}')
            ctx = '/' + ipath
            if fc_escape(ctx) not in have_fc:
                add_fc.append(f'{fc_escape(ctx)} u:object_r:{label(part, ipath, is_dir)}:s0')
        for path, lines in ((fsc, add_fs), (fcc, add_fc)):
            if lines:
                txt = open(path).read()
                if not txt.endswith('\n'):
                    txt += '\n'
                open(path, 'w').write(txt + '\n'.join(lines) + '\n')
        print(f'{part}: +{len(add_fs)} fs_config, +{len(add_fc)} file_contexts')
    print(f'new files {new}, replaced {replaced}')


if __name__ == '__main__':
    main(sys.argv[1])
