#!/bin/bash
# Run only in a fresh disposable lab container, after copying the two packages.
set -euo pipefail
test -f /.dockerenv
cd /tmp/delivery
cfg=/etc/mini-poll.json
db=/var/lib/mini-poll/history.db
lib=/usr/lib/x86_64-linux-gnu/libsqlite3.so.0
test ! -e "$cfg" && test ! -e /var/lib/mini-poll || exit 1
if command -v mini-poll || id scada-ops 2>/dev/null || id scada-svc 2>/dev/null; then exit 1; fi
mkdir results
svc() { runuser -u scada-svc -- "$@"; }
ops() { runuser -u scada-ops -- "$@"; }
set_samples() { ops sh -c 'printf "{\"samples\": %d}\n" "$1" > /etc/mini-poll.json' sh "$1"; }
rows() { svc sqlite3 -readonly "$db" 'SELECT count(*) FROM tag_history'; }
dump() { svc sqlite3 -readonly "$db" '.dump' > "$1"; }
deploy() {
    echo "Install mini-poll-$1.tar.gz"
    mkdir "$1"
    tar -xzf "mini-poll-$1.tar.gz" -C "$1"
    sh "$1/install.sh"
}
{
    echo "Before: no mini-poll, config, accounts or history"
    python -V
    dpkg-query -W sqlite3 libsqlite3-0
    sqlite3 :memory: "SELECT 'sqlite3 before: ' || sqlite_version()"
    sha256sum "$lib" > library.sha
    cat library.sha
    sha256sum -c SHA256SUMS
    deploy 1.0.0
    svc mini-poll
    test "$(rows)" = 5
    echo "sqlite3 after: $(rows) rows"
    dpkg-query -W sqlite3 libsqlite3-0
    sha256sum -c library.sha
} 2>&1 | tee results/r2.txt
{
    echo "Account: $(svc id -un)"
    echo "read config and append readings:"
    svc cat "$cfg"
    svc mini-poll
    echo "open config for writing:"
    if svc sh -c ': >> /etc/mini-poll.json'; then exit 1; fi
    echo "Account: $(ops id -un)"
    echo "write config and read it back:"
    set_samples 1
    ops cat "$cfg"
    echo "read history:"
    if ops head -c 1 "$db"; then exit 1; fi
    echo "PASS: 2 allowed, 2 denied"
} 2>&1 | tee results/r3.txt
{
    echo "normal: samples=1"
    svc mini-poll
    before=$(rows)
    set_samples 0
    echo "invalid: $(ops cat "$cfg")"
    rc=0
    svc mini-poll || rc=$?
    echo "exit=$rc rows_before=$before rows_after=$(rows)"
    test "$rc" = 2 && test "$before" = "$(rows)" || exit 1
    set_samples 1
} 2>&1 | tee results/r4.txt
{
    for n in 1 3; do
        set_samples "$n"
        echo "scada-ops: $(ops cat "$cfg")"
        a=$(rows)
        svc mini-poll
        b=$(rows)
        echo "sqlite3: before=$a after=$b added=$((b-a))"
        test "$((b-a))" = "$((5*n))"
    done
    cp "$cfg" config.before
} 2>&1 | tee results/r5.txt
{
    svc mini-poll --version
    before=$(rows)
    deploy 1.1.0
    cmp config.before "$cfg"
    echo "config unchanged: $(ops cat "$cfg")"
    echo "rows before=$before after install=$(rows)"
    test "$before" = "$(rows)"
    svc mini-poll
    echo "rows after launch=$(rows)"
    test "$(rows)" = "$((before+15))"
} 2>&1 | tee results/r6.txt
{
    backup=/var/lib/mini-poll/backup.db
    dump original.sql
    a=$(rows)
    echo "sqlite3 .backup: rows=$a"
    svc sqlite3 "$db" ".backup '$backup'"
    svc mini-poll
    b=$(rows)
    echo "after change: rows=$b"
    test "$b" = "$((a+15))"
    svc sqlite3 "$db" ".restore '$backup'"
    echo "sqlite3 .restore: rows=$(rows)"
    dump restored.sql
    cmp original.sql restored.sql
    echo "cmp original.sql restored.sql: identical"
    sha256sum original.sql restored.sql
    check=$(svc sqlite3 "$db" 'PRAGMA integrity_check')
    echo "PRAGMA integrity_check: $check"
    test "$check" = ok
} 2>&1 | tee results/r7.txt
