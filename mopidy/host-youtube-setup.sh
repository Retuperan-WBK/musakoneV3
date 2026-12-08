#!/bin/sh
# One-time setup of the YouTube Music backend on a Mopidy host outside Docker
# (apt Mopidy run by systemd, like the clubroom machine). Run as root. Safe to rerun.
# The Docker image does the same through Dockerfile + entrypoint.sh.
set -eu

CONF=${MOPIDY_CONF:-/etc/mopidy/mopidy.conf}
PACKAGES='yt-dlp[default] ytmusicapi'
# Debian/Ubuntu with Python 3.11+ refuse system-wide pip installs without this;
# older pip ignores it.
export PIP_BREAK_SYSTEM_PACKAGES=1

# System-wide, so the mopidy service user sees it (a --user install does not count).
# shellcheck disable=SC2086
python3 -m pip install --upgrade Mopidy-YouTube==4.0.2 $PACKAGES

if grep -q '^\[youtube\]' "$CONF"; then
    echo "$CONF already has a [youtube] section, left alone. It needs:" >&2
    echo "  enabled = true / musicapi_enabled = true / youtube_dl_package = yt_dlp / allow_cache = true" >&2
else
    cat >> "$CONF" <<'EOF'

[youtube]
enabled = true
musicapi_enabled = true
youtube_dl_package = yt_dlp
# yt-dlp downloads each track into the Mopidy cache dir; raw stream urls answer 403
allow_cache = true
EOF
fi

# YouTube breaks its private API regularly and the fix is a newer yt-dlp/ytmusicapi.
cat > /usr/local/sbin/mopidy-yt-update <<EOF
#!/bin/sh
export PIP_BREAK_SYSTEM_PACKAGES=1
versions() { python3 -m pip list --disable-pip-version-check 2>/dev/null | grep -i -E '^(yt-dlp|ytmusicapi) '; }
before=\$(versions)
python3 -m pip install --upgrade --quiet --disable-pip-version-check $PACKAGES || exit 0
[ "\$before" = "\$(versions)" ] && exit 0
# Running Mopidy still has the old modules loaded. Restart it, but never mid-song;
# a skipped restart is retried the next night. A paused queue is lost on restart.
curl -fsS -m 5 -H 'Content-Type: application/json' \\
    -d '{"jsonrpc":"2.0","id":1,"method":"core.playback.get_state"}' \\
    http://127.0.0.1:6680/mopidy/rpc | grep -q '"playing"' && exit 0
systemctl restart mopidy
EOF
chmod 755 /usr/local/sbin/mopidy-yt-update

cat > /etc/systemd/system/mopidy-yt-update.service <<'EOF'
[Unit]
Description=Upgrade yt-dlp and ytmusicapi for Mopidy-YouTube
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/mopidy-yt-update
EOF

cat > /etc/systemd/system/mopidy-yt-update.timer <<'EOF'
[Unit]
Description=Nightly yt-dlp upgrade for Mopidy-YouTube

[Timer]
OnCalendar=*-*-* 06:00
Persistent=true

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now mopidy-yt-update.timer

echo "Done. Restart Mopidy to load the backend (this stops playback and clears the queue):"
echo "  systemctl restart mopidy"
