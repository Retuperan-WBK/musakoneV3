# MusakoneV3 Backend

Mopidy music server backend for MusakoneV3.

## Services

- **Mopidy**: Music server with HTTP API and WebSocket support
  - Port 6600: MPD protocol
  - Port 6680: HTTP/WebSocket JSON-RPC API

## Quick Start

```bash
# Build and start services
docker-compose up -d

# View logs
docker-compose logs -f mopidy

# Stop services
docker-compose down

# Rebuild after config changes
docker-compose up -d --build
```

## Configuration

Edit `mopidy/mopidy.conf` to customize Mopidy settings.

## dåka.nu

`mopidy-daka/` is a Mopidy backend for the dåka.nu file index (`daka:` uris). It shows up
as a `dåka.nu` root directory in browse, and search covers its `TRACKS/` folder (artist
and title only, taken from the file names; refreshed daily). The Docker image installs it.
On a Mopidy host outside Docker:

```bash
pip install "git+https://github.com/Retuperan-WBK/musakoneV3#subdirectory=mopidy/mopidy-daka"
# restart Mopidy; disable with `[daka] enabled = false`
```

Self-check: `python3 mopidy-daka/mopidy_daka.py` (needs Mopidy importable).

## YouTube Music

The image ships [Mopidy-YouTube](https://github.com/natumbri/mopidy-youtube) with
`musicapi_enabled`, so search also returns YouTube Music tracks (`youtube:video:<id>` uris).
This is the private API the YouTube Music app talks to: no account, no API key, about
128 kbps Opus. Disable with `[youtube] enabled = false`.

- **Playback** goes through `allow_cache`: yt-dlp downloads the track into
  `/var/cache/mopidy/youtube` and Mopidy plays the file. Expect roughly 10 s before a track
  that is not cached yet starts. Nothing prunes that directory; clear it when the cache
  volume fills up.
- **Breakage** is expected, YouTube changes this API often. `entrypoint.sh` upgrades yt-dlp
  and ytmusicapi on every container start and once a day (`YT_UPDATE_INTERVAL`, seconds).
  After a daily upgrade it restarts Mopidy as soon as nothing is playing, which needs the
  `restart: unless-stopped` policy from `docker-compose.yml`. A break stays broken until
  upstream releases a fix.
- **Deno** is in the image because yt-dlp needs a JavaScript runtime for YouTube.

On a Mopidy host outside Docker (apt Mopidy under systemd, like the clubroom machine),
run `host-youtube-setup.sh` as root. It installs the packages system-wide, adds the
`[youtube]` config block and a nightly `mopidy-yt-update` timer that upgrades yt-dlp and
restarts Mopidy when nothing is playing.

The host needs Python 3.11+ for that upgrade to mean anything: yt-dlp dropped Python 3.10,
so on Ubuntu 22.04 pip stays on yt-dlp 2026.10.21 forever. That version works as of
2026-12-08 and will stop working at the next YouTube change.

## API Access

- HTTP JSON-RPC: `http://localhost:6680/mopidy/rpc`
- WebSocket: `ws://localhost:6680/mopidy/ws`
- Web client: `http://localhost:6680/`

## Adding Music

Place music files in the `mopidy-media` volume or configure additional volumes in `docker-compose.yml`.

```yaml
volumes:
  - /path/to/your/music:/var/lib/mopidy/media
```

Then scan the library:

```bash
docker-compose exec mopidy mopidy local scan
```
