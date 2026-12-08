/**
 * Format duration in milliseconds to human-readable time string (M:SS)
 *
 * @param ms - Duration in milliseconds
 * @returns Formatted time string (e.g., "3:45", "0:00")
 */
export function formatDuration(ms: number): string {
    if (!ms || ms < 0) return '0:00';
    const seconds = Math.floor(ms / 1000);
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${secs.toString().padStart(2, '0')}`;
}

const SOURCES: Record<string, string> = {
    youtube: 'YT',
    yt: 'YT',
    tidal: 'Tidal',
    spotify: 'Spotify',
    daka: 'dåka',
    local: 'Local',
    file: 'Local',
};

/**
 * Short name of the Mopidy backend a uri belongs to, taken from its scheme.
 *
 * @param uri - Mopidy uri (e.g., "youtube:video:abc", "tidal:track:1")
 * @returns Label such as "YT" or "Tidal"; the bare scheme for unknown backends
 */
export function sourceLabel(uri: string): string {
    const scheme = uri.slice(0, Math.max(uri.indexOf(':'), 0));
    return SOURCES[scheme] ?? scheme;
}
