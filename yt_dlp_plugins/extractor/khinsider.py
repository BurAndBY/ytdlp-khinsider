#!/usr/bin/env python
# -*- coding: UTF-8 -*-

import html
import re
from urllib.parse import unquote, urljoin, urlparse

from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.utils import (
    ExtractorError,
    clean_html,
    determine_ext,
    int_or_none,
    parse_duration,
    parse_filesize,
    unescapeHTML,
)


class _KHInsiderBaseIE(InfoExtractor):
    _BASE_URL = 'https://downloads.khinsider.com'

    def _media_formats(self, webpage, page_url):
        """Find all usable audio sources, regardless of markup or format."""
        candidates = []
        # Audio and source tags may put src before or after type, and use either quote style.
        for tag in re.findall(r'<(?:audio|source)\b[^>]*>', webpage, flags=re.I):
            attrs = dict((key.lower(), html.unescape(value)) for key, value in re.findall(
                r'''([\w:-]+)\s*=\s*["']([^"']+)["']''', tag, flags=re.I))
            if attrs.get('src'):
                candidates.append((attrs['src'], attrs.get('type'), None))
        # Some pages expose a direct download link without an audio element, often followed by "(6.83 MB)".
        for value, size_str in re.findall(
                r'''<a\b[^>]+href\s*=\s*["']([^"']+\.(?:mp3|flac)(?:\?[^"']*)?)["'][^>]*>.*?</a>(?:\s*\(([^)]+)\))?''',
                webpage, flags=re.I | re.S):
            candidates.append((html.unescape(value), None, size_str))
        formats_by_url = {}
        for source, mime, size_str in candidates:
            source = urljoin(page_url, unescapeHTML(source))
            ext = determine_ext(source) or ((mime or '').split('/')[-1].lower() if mime else None)
            if ext not in ('mp3', 'flac'):
                continue
            filesize = parse_filesize(size_str) if size_str else None
            if source not in formats_by_url:
                fmt = {
                    'url': source,
                    'ext': ext,
                    'format_id': ext,
                    'vcodec': 'none',
                    'quality': 1 if ext == 'flac' else 0,
                }
                if filesize:
                    fmt['filesize_approx'] = filesize
                formats_by_url[source] = fmt
            elif filesize and not formats_by_url[source].get('filesize_approx'):
                formats_by_url[source]['filesize_approx'] = filesize
        return list(formats_by_url.values())

    def _title(self, webpage, fallback):
        title = self._html_search_regex(
            (r'<meta\s+[^>]*property=["\']og:title["\'][^>]*content=["\']([^"\']+)',
             r'<h2\b[^>]*>(.*?)</h2>', r'<title\b[^>]*>(.*?)</title>'),
            webpage, 'title', default=None, fatal=False)
        return clean_html(title).strip() if title else fallback

    def _extract_list_field(self, webpage, label):
        raw = self._search_regex(
            rf'{label}\s*:\s*(.*?)(?:<br\b|</p>)',
            webpage, label, default=None, fatal=False, flags=re.I | re.S)
        if not raw:
            return []
        return [item for item in (part.strip() for part in clean_html(raw).split(',')) if item]

    def _extract_thumbnails(self, webpage, page_url):
        thumbnails, seen = [], set()
        for idx, block in enumerate(re.findall(
                r'<div\b[^>]*class=["\'][^"\']*\balbumImage\b[^"\']*["\'][^>]*>(.*?)</div>',
                webpage, flags=re.I | re.S)):
            thumb_src = self._search_regex(
                r'<img\b[^>]*src=["\']([^"\']+)["\']', block, 'thumbnail', default=None, fatal=False)
            full_href = self._search_regex(
                r'<a\b[^>]*href=["\']([^"\']+)["\']', block, 'cover', default=None, fatal=False)
            for url_part, tid, pref in ((thumb_src, f'thumb_{idx}', -1), (full_href, f'cover_{idx}', 1)):
                if not url_part:
                    continue
                img_url = urljoin(page_url, unescapeHTML(url_part))
                if img_url not in seen:
                    seen.add(img_url)
                    thumbnails.append({'url': img_url, 'id': tid, 'preference': pref})
        return thumbnails

    def _album_metadata(self, webpage, page_url):
        meta = {}
        album_title = self._title(webpage, None)
        if album_title:
            meta['album'] = album_title
        thumbnails = self._extract_thumbnails(webpage, page_url)
        if thumbnails:
            meta['thumbnails'] = thumbnails
        release_year = int_or_none(self._html_search_regex(
            r'Year\s*:\s*<b>(\d{4})</b>', webpage, 'release year', default=None, fatal=False))
        if release_year:
            meta['release_year'] = release_year
        artists = (
            self._extract_list_field(webpage, 'Composed by')
            or self._extract_list_field(webpage, 'Developed by')
            or self._extract_list_field(webpage, 'Published by'))
        if artists:
            meta['artists'] = artists
            meta['album_artists'] = artists
        uploader_raw = self._search_regex(
            r'Uploaded\s+by\s*:\s*(.*?)(?:<br\b|</p>)',
            webpage, 'uploader', default=None, fatal=False, flags=re.I | re.S)
        uploader = clean_html(uploader_raw).strip() if uploader_raw else None
        if uploader:
            meta['uploader'] = uploader
        tags = []
        for tag in self._extract_list_field(webpage, 'Platforms') + self._extract_list_field(webpage, 'Album type'):
            if tag not in tags:
                tags.append(tag)
        if tags:
            meta['tags'] = tags
        return meta

    def _parse_songlist(self, webpage, album_id):
        songlist = self._search_regex(
            r'<table\b[^>]*\bid=["\']songlist["\'][^>]*>(.*?)</table>',
            webpage, 'song list', flags=re.I | re.S)
        tracks, seen = [], set()
        for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', songlist, flags=re.I | re.S):
            link = re.search(
                r'<a\b[^>]*href=["\'](/game-soundtracks/album/[^"\']+)["\'][^>]*>(.*?)</a>',
                row, flags=re.I | re.S)
            if not link:
                continue
            path, raw_title = link.groups()
            song_url = urljoin(self._BASE_URL, path)
            song_id = urlparse(song_url).path.rsplit('/', 1)[-1]
            # Album navigation contains a self-link (currently labelled "Change Log").
            if song_id == album_id or song_id in seen or song_id.lower() in ('get_app', 'change_log'):
                continue
            seen.add(song_id)
            num_raw = self._search_regex(
                r'<td\b[^>]*class=["\'][^"\']*album-track-number[^"\']*["\'][^>]*>(.*?)</td>',
                row, 'track number', default=None, fatal=False, flags=re.I | re.S)
            dur_raw = self._search_regex(
                r'<td\b[^>]*class=["\'][^"\']*album-track-duration[^"\']*["\'][^>]*>(.*?)</td>',
                row, 'duration', default=None, fatal=False, flags=re.I | re.S)
            tracks.append({
                'id': song_id,
                'url': song_url,
                'title': clean_html(raw_title).strip() or song_id,
                'track_number': int_or_none(clean_html(num_raw).strip().rstrip('.')) if num_raw else None,
                'duration': parse_duration(clean_html(dur_raw).strip()) if dur_raw else None,
            })
        return tracks

    @staticmethod
    def _track_number_from_id(track_id):
        decoded = unquote(unquote(track_id))
        match = re.match(r'^(\d+)\.', decoded)
        return int_or_none(match.group(1)) if match else None

    @staticmethod
    def _year_from_title(title):
        match = re.search(r'\((\d{4})\)\s*$', title or '')
        return int_or_none(match.group(1)) if match else None


class KHInsiderTrackIE(_KHInsiderBaseIE):
    __version__ = '0.2.0'
    _WORKING = True
    IE_NAME = 'khinsider_track'
    IE_DESC = "Bur's KHInsider VGM Downloader [MP3 and FLAC]"
    IE_BUG_REPORT = 'Please report this issue on https://github.com/burandby/bursytdlps'
    _VALID_URL = r'https?://downloads\.khinsider\.com/game-soundtracks/album/[^/]+/(?P<id>[^/?#]+)'

    def _real_extract(self, url):
        track_id = self._match_id(url)
        webpage = self._download_webpage(url, track_id)
        title = self._html_search_regex(r'Song\s+name\s*:\s*</?[^>]*>\s*([^<\r\n]+)', webpage,
                                        'song title', default=None, fatal=False)
        title = clean_html(title).strip() if title else clean_html(track_id.rsplit('.', 1)[0]).strip()
        formats = self._media_formats(webpage, url)
        if not formats:
            raise ExtractorError('Could not find an MP3 or FLAC URL')
        info = {
            'id': track_id,
            'title': title,
            'track': title,
            'formats': formats,
        }
        album = self._html_search_regex(
            r'Album\s+name\s*:\s*</?[^>]*>\s*([^<\r\n]+)', webpage, 'album name', default=None, fatal=False)
        if album:
            info['album'] = clean_html(album).strip()
        track_number = self._track_number_from_id(track_id)
        if track_number is not None:
            info['track_number'] = track_number

        album_path = self._search_regex(
            r'<p\b[^>]*class=["\'][^"\']*song-album-link[^"\']*["\'][^>]*>.*?<a\b[^>]*href=["\'](/game-soundtracks/album/[^"\']+)["\']',
            webpage, 'album link', default=None, fatal=False, flags=re.I | re.S)
        if album_path:
            album_url = urljoin(self._BASE_URL, unescapeHTML(album_path))
            album_id = urlparse(album_url).path.rstrip('/').rsplit('/', 1)[-1]
            album_page = self._download_webpage(
                album_url, track_id, note='Downloading album metadata', fatal=False, impersonate=True)
            if album_page:
                info.update(self._album_metadata(album_page, album_url))
                try:
                    for row in self._parse_songlist(album_page, album_id):
                        if row['id'] == track_id:
                            if row['duration'] is not None:
                                info['duration'] = row['duration']
                            if row['track_number'] is not None:
                                info['track_number'] = row['track_number']
                            break
                except ExtractorError:
                    pass

        if 'release_year' not in info and info.get('album'):
            year = self._year_from_title(info['album'])
            if year:
                info['release_year'] = year
        return info


class KhinsiderAlbumIE(_KHInsiderBaseIE):
    __version__ = '0.2.0'
    _WORKING = True
    IE_NAME = 'khinsider:album'
    IE_DESC = "Bur's KHInsider VGM Downloader [MP3 and FLAC]"
    IE_BUG_REPORT = 'Please report this issue on https://github.com/burandby/bursytdlps'
    _VALID_URL = r'https?://downloads\.khinsider\.com/game-soundtracks/album/(?P<id>[\w-]+)'

    def _real_extract(self, url):
        album_id = self._match_id(url)
        webpage = self._download_webpage(url, album_id, impersonate=True)
        album_meta = self._album_metadata(webpage, url)
        title = album_meta.get('album') or self._title(webpage, album_id.replace('-', ' ').title())
        rows = self._parse_songlist(webpage, album_id)
        entries = []
        for row in rows:
            song_title = row['title']
            try:
                song_page = self._download_webpage(row['url'], album_id, note=f'Downloading page for {song_title}')
                formats = self._media_formats(song_page, row['url'])
                if not formats:
                    self.report_warning(f'Could not find MP3 or FLAC URL for {song_title}')
                    continue
                entry = dict(album_meta)
                entry.update({
                    'id': row['id'],
                    'title': song_title,
                    'track': song_title,
                    'formats': formats,
                    'webpage_url': row['url'],
                })
                track_number = row['track_number'] if row['track_number'] is not None else self._track_number_from_id(row['id'])
                if track_number is not None:
                    entry['track_number'] = track_number
                if row['duration'] is not None:
                    entry['duration'] = row['duration']
                entries.append(entry)
            except ExtractorError as err:
                self.report_warning(f'Error extracting {song_title}: {err}')
        playlist_kwargs = {
            k: v for k, v in album_meta.items()
            if k in ('thumbnails', 'artists', 'album_artists', 'uploader', 'tags', 'release_year')
        }
        return self.playlist_result(entries, album_id, title, **playlist_kwargs)
