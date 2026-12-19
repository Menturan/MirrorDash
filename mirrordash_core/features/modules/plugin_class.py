# SPDX-License-Identifier: AGPL-3.0-only
"""Imports a module's plugin class from the folder the module is installed in. Runs the module's code, so
only in a process of the module's own user (ARCHITECTURE #41), never in the core's."""

import importlib.machinery
import importlib.util
import site
import sys

from mirrordash_core.features.modules.module_files import module_folder


def load_plugin_class(ep):
    """The class of the entry point ep. Its folder comes after the core's packages: a module's copy of one
    (uv installs every dependency) never shadows them. Its own package is the exception, taken from its
    folder: the core's venv can hold an older version of it (the image's clock). addsitedir runs the
    folder's .pth files."""
    if (folder := module_folder(ep)) and folder not in sys.path:
        site.addsitedir(folder)
        package = ep.module.split(".")[0]
        spec = importlib.machinery.PathFinder.find_spec(package, [folder])
        if spec and spec.loader and package not in sys.modules:
            sys.modules[package] = module = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(module)
            except BaseException:
                del sys.modules[package]
                raise
    return ep.load()
