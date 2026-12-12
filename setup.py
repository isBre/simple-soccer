"""The compiled twins of the hot Python modules (docs/architecture.md "Speed"): built by `pip install -e .` (pyproject.toml lists
Cython for the build) or in place by `python3 setup.py build_ext --inplace`. Each is optional: without Cython or a C
compiler the install goes on and the pure-Python modules run (identical play, slower). FMA contraction is off so every
a * b + c rounds twice, as in Python, libm functions are called (never rewritten: pow(x, 2.0) is not x * x) and complex
numbers keep the sign of a zero part (CYTHON_CCOMPLEX=0)."""
import sys

from setuptools import setup

MODULES = ["soccer.core._physics", "soccer.ai.nets._obs", "soccer.ai.nets._netact", "soccer.ai.rules._kit"]
ext_modules = []
try:
    from Cython.Build import cythonize
    from setuptools import Extension
    # the libm calls stay calls, as CPython makes them: clang would otherwise rewrite pow(x, 2.0) as x * x (libm's pow is
    # off by one unit in the last place now and then, so x ** 2 in Python differs) and could fold the others
    args = ["-O3", "-ffp-contract=off", "-fno-fast-math"] + ["-fno-builtin-" + f for f in (
        "pow", "hypot", "exp", "log", "atan2", "cos", "sin", "sqrt")]
    # CYTHON_CCOMPLEX=0: Cython's own struct for `double complex`, whose parts are copied as they are; C99 _Complex builds
    # x + y * I, which turns a real part of -0.0 into +0.0 (reading a Python complex and making one both go through it)
    ext_modules = cythonize([Extension(m, [m.replace(".", "/") + ".pyx"], extra_compile_args=args,
                                       define_macros=[("CYTHON_CCOMPLEX", "0")]) for m in MODULES],
                            compiler_directives={"language_level": 3}, quiet=True)
except Exception as e:                                   # no Cython at build time: the pure-Python modules run
    print("simple-soccer: compiled modules skipped (%s)" % e, file=sys.stderr)

setup(ext_modules=ext_modules)
