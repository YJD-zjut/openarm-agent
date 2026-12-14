set -eu
PYTHONPATH="$(realpath ../../v18p/lib):$(realpath ../../v10/torchlib)" ../../v10/benchmark/bin/python -B tokens18p.py
