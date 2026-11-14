"""Reuse an existing local MuJoCo Menagerie checkout for dimOS simulation."""

import argparse
import importlib.util
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default=str(Path.home() / '.cache/robot_descriptions/mujoco_menagerie'))
    args = parser.parse_args()
    source = Path(args.source).resolve(strict=True)
    if not (source / 'unitree_go1').is_dir() or not (source / 'unitree_go2').is_dir():
        raise ValueError('Source must contain both unitree_go1 and unitree_go2 Menagerie models')
    spec = importlib.util.find_spec('mujoco_playground')
    if spec is None or not spec.submodule_search_locations:
        raise RuntimeError('Install the upstream sim extra before linking Menagerie')
    target = Path(next(iter(spec.submodule_search_locations))) / 'external_deps' / 'mujoco_menagerie'
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() and target.resolve() == source:
        print(f'already linked: {target} -> {source}')
        return
    if target.exists() or target.is_symlink():
        raise FileExistsError(f'Will not overwrite existing Menagerie: {target}')
    target.symlink_to(source, target_is_directory=True)
    print(f'linked: {target} -> {source}')


if __name__ == '__main__':
    main()
