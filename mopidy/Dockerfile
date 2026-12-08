FROM debian:bookworm-slim

RUN apt-get update
RUN apt-get install -y --no-install-recommends \
    mopidy \
    python3-pip \
    glib-networking \
    gstreamer1.0-libav \
    curl

# dåka.nu backend (glib-networking above gives GStreamer https)
COPY mopidy-daka /opt/mopidy-daka
RUN pip install --break-system-packages /opt/mopidy-daka

# YouTube Music backend. Mopidy-YouTube is pinned (4.0.4+ needs Python 3.13);
# yt-dlp and ytmusicapi are refreshed at runtime by entrypoint.sh.
RUN pip install --break-system-packages Mopidy-YouTube==4.0.2 "yt-dlp[default]" ytmusicapi
# yt-dlp needs a JavaScript runtime to solve YouTube's stream challenges
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno
COPY entrypoint.sh /entrypoint.sh

# Create directories with proper permissions
RUN mkdir -p /var/lib/mopidy/local /var/lib/mopidy/media /var/lib/mopidy/playlists && \
    mkdir -p /var/cache/mopidy && \
    mkdir -p /config && \
    chown -R mopidy:audio /var/lib/mopidy /var/cache/mopidy /config

# Switch to mopidy user (created by mopidy package)
USER mopidy
WORKDIR /var/lib/mopidy

# Copy configuration
COPY --chown=mopidy:audio mopidy.conf /config/mopidy.conf

# Expose ports
# 6600: MPD server
# 6680: HTTP server (JSON-RPC API)
EXPOSE 6600 6680

# Run Mopidy
ENTRYPOINT ["/entrypoint.sh"]
CMD ["mopidy", "--config", "/config/mopidy.conf"]
