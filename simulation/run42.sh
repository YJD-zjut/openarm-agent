set -eu
d=../../d42
bash benchha.sh replay42.py >$d/replay.log 2>$d/replay.err
bash benchha.sh score42.py YA/{B,K}{41,42,43,44} >$d/paired.log 2>$d/paired.err
