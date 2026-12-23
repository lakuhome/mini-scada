#!/bin/sh
set -eu
for v in 1.0.0 1.1.0; do
    python practice/0302-pz05/build.py "$v"
    t=$(mktemp -d)
    tar -xzf "mini-poll-$v.tar.gz" -C "$t"
    (
        cd "$t"
        ./mini-poll.pyz --version | grep -Fx "mini-poll $v"
        ./mini-poll.pyz --config defaults.json --db test.db
        python -c 'import sqlite3; assert sqlite3.connect("test.db").execute("select count(*) from tag_history where quality=\"GOOD\"").fetchone() == (5,)'
        echo '{"samples":0}' > invalid.json
        rc=0
        ./mini-poll.pyz --config invalid.json --db test.db || rc=$?
        test "$rc" = 2
    )
done
sha256sum mini-poll-*.tar.gz > SHA256SUMS
sha256sum -c SHA256SUMS
