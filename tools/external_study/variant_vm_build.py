"""Stable CLI for the user-launched optimized qualification pipeline.

Compilation/full qualification use WHPX. Exact-artifact compatibility and all
research episodes use TCG. Importing this module starts no process.
"""
from variant_optimized_build import main


if __name__=='__main__':
    main()
