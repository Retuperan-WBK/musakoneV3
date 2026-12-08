#!/bin/sh
# YouTube breaks its private API regularly and the fix is always a newer yt-dlp
# (streams) or ytmusicapi (search). Pull both on start and once a day, into the
# mopidy user's site-packages, which shadow the versions baked into the image.
PACKAGES="yt-dlp[default] ytmusicapi"
RPC=http://127.0.0.1:6680/mopidy/rpc

update() {
    # A failed update (no network, PyPI down) keeps the installed versions.
    python3 -m pip install --user --upgrade --quiet --break-system-packages \
        --disable-pip-version-check $PACKAGES \
        || echo "entrypoint: yt-dlp/ytmusicapi update failed, keeping current" >&2
}

versions() {
    python3 -m pip list --disable-pip-version-check 2>/dev/null | grep -i -E '^(yt-dlp|ytmusicapi) '
}

state() {
    curl -fsS -m 5 -H 'Content-Type: application/json' \
        -d '{"jsonrpc":"2.0","id":1,"method":"core.playback.get_state"}' "$RPC"
}

update

(
    while sleep "${YT_UPDATE_INTERVAL:-86400}"; do
        before=$(versions)
        update
        [ "$before" = "$(versions)" ] && continue
        # Running Mopidy still has the old modules loaded. Restart it (the
        # container restart policy brings it back), but never mid-song.
        # ponytail: a paused or leftover queue is lost on this restart.
        # Set [core] restore_state = true if that ever bites.
        while state | grep -q '"playing"'; do sleep 300; done
        echo "entrypoint: yt-dlp/ytmusicapi updated, restarting Mopidy" >&2
        kill -TERM 1
    done
) &

exec "$@"
