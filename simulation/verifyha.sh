set -eu
bash hm.sh testha.py
bash hm.sh checkha.py H0/U HA/U HA/K H0/K HR/U HR/K
bash benchha.sh scoreha.py H0/U HA/U HA/K H0/K | grep '^MROW'
