# Copyright IBM Corp. 2026.

from setuptools import setup, Extension

setup(
    name="console-listener",
    version="1.0.0",
    description="z/OS operator MODIFY command listener",
    packages=["console_listener"],
    ext_modules=[
        Extension(
            name="console_listener._console",
            sources=["console_listener/_console.c"],
            define_macros=[("_OPEN_SYS", None), ("_XOPEN_SOURCE", "600")],
        )
    ],
    install_requires=["Flask"],
    entry_points={
        "console_scripts": [
            "console-listener=console_listener.__main__:main",
        ],
    },
)

