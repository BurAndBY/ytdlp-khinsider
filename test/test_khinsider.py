#!/usr/bin/env python
# -*- coding: UTF-8 -*-

import unittest
from unittest.mock import patch

import yt_dlp

from yt_dlp_plugins.extractor.khinsider import KHInsiderTrackIE, KhinsiderAlbumIE


ALBUM_HTML = """
<html><head><title>Test Album</title></head><body>
<div id="pageContent">
<h2>Donkey Kong Bananza: DK Island &amp; Emerald Rush</h2>
<p align="left">
    Platforms: <a href="/game-soundtracks/switch-2">Switch 2</a><br>
    Year: <b>2025</b><br>
    Developed by: <a href="/dev/1">1-Up Studio</a>, <a href="/dev/2">Nintendo</a><br>
    Published by: <a href="/pub/1">Nintendo</a><br>
    Album type: <b><a href="/game-soundtracks/gamerips">Gamerip</a></b><br>
    Uploaded by: <a href="/members/1">Tatus</a><br>
    <div class="albumImage">
        <a href="https://jetta.vgmtreasurechest.com/soundtracks/test-album/Cover.jpg" target="_blank">
            <img src="https://jetta.vgmtreasurechest.com/soundtracks/test-album/thumbs/Cover.jpg">
        </a>
    </div>
</p>
<table id="songlist">
    <tr id="songlist_header"><th>#</th><th>Song Name</th></tr>
    <tr>
        <td class="album-track-number">1.</td>
        <td class="clickable-row album-track-title"><a href="/game-soundtracks/album/test-album/01.%2520Track%2520One.mp3">Track One</a></td>
        <td class="clickable-row album-track-duration"><a href="/game-soundtracks/album/test-album/01.%2520Track%2520One.mp3">4:26</a></td>
    </tr>
    <tr>
        <td class="album-track-number">2.</td>
        <td class="clickable-row album-track-title"><a href="/game-soundtracks/album/test-album/02.%2520Track%2520Two.mp3">Track Two</a></td>
        <td class="clickable-row album-track-duration"><a href="/game-soundtracks/album/test-album/02.%2520Track%2520Two.mp3">3:47</a></td>
    </tr>
</table>
</div>
</body></html>
"""

TRACK_HTML = """
<html><body>
<p class="song-album-link"><a href="/game-soundtracks/album/test-album">Donkey Kong Bananza</a></p>
<p><span class="song-metadata">Album name: <b>Donkey Kong Bananza (2025)</b><br>
Song name: <b>Track One</b></span></p>
<p class="song-format"><a href="https://jetta.vgmtreasurechest.com/soundtracks/test-album/01.%20Track%20One.mp3"><span>MP3</span></a> (8.46 MB)</p>
<p class="song-format"><a href="https://jetta.vgmtreasurechest.com/soundtracks/test-album/01.%20Track%20One.flac"><span>FLAC</span></a> (26.77 MB)</p>
<audio id="audio" src="https://jetta.vgmtreasurechest.com/soundtracks/test-album/01.%20Track%20One.mp3"></audio>
</body></html>
"""

TRACK_TWO_HTML = """
<html><body>
<p class="song-album-link"><a href="/game-soundtracks/album/test-album">Donkey Kong Bananza</a></p>
<p><span class="song-metadata">Album name: <b>Donkey Kong Bananza (2025)</b><br>
Song name: <b>Track Two</b></span></p>
<p class="song-format"><a href="https://jetta.vgmtreasurechest.com/soundtracks/test-album/02.%20Track%20Two.mp3"><span>MP3</span></a> (7.06 MB)</p>
</body></html>
"""


class TestKHInsiderExtractors(unittest.TestCase):
    def setUp(self):
        self.ydl = yt_dlp.YoutubeDL({'quiet': True})

    def test_track_extracts_full_metadata_with_album_page(self):
        ie = KHInsiderTrackIE(self.ydl)
        track_url = 'https://downloads.khinsider.com/game-soundtracks/album/test-album/01.%2520Track%2520One.mp3'
        album_url = 'https://downloads.khinsider.com/game-soundtracks/album/test-album'

        def fake_download(url, *args, **kwargs):
            if url == track_url:
                return TRACK_HTML
            if url == album_url:
                self.assertTrue(kwargs.get('impersonate'))
                return ALBUM_HTML
            raise AssertionError(f'Unexpected URL: {url}')

        with patch.object(ie, '_download_webpage', side_effect=fake_download):
            info = ie._real_extract(track_url)

        self.assertEqual(info['id'], '01.%2520Track%2520One.mp3')
        self.assertEqual(info['title'], 'Track One')
        self.assertEqual(info['track'], 'Track One')
        self.assertEqual(info['track_number'], 1)
        self.assertEqual(info['album'], 'Donkey Kong Bananza: DK Island & Emerald Rush')
        self.assertEqual(info['artists'], ['1-Up Studio', 'Nintendo'])
        self.assertEqual(info['album_artists'], ['1-Up Studio', 'Nintendo'])
        self.assertEqual(info['release_year'], 2025)
        self.assertEqual(info['duration'], 266)
        self.assertEqual(info['uploader'], 'Tatus')
        self.assertEqual(info['tags'], ['Switch 2', 'Gamerip'])
        self.assertEqual(len(info['thumbnails']), 2)
        self.assertEqual(info['formats'][0]['filesize_approx'], 8460000)
        self.assertEqual(info['formats'][1]['filesize_approx'], 26770000)

    def test_track_fallback_when_album_page_unavailable(self):
        ie = KHInsiderTrackIE(self.ydl)
        track_url = 'https://downloads.khinsider.com/game-soundtracks/album/test-album/01.%2520Track%2520One.mp3'

        def fake_download(url, *args, **kwargs):
            if url == track_url:
                return TRACK_HTML
            return None

        with patch.object(ie, '_download_webpage', side_effect=fake_download):
            info = ie._real_extract(track_url)

        self.assertEqual(info['title'], 'Track One')
        self.assertEqual(info['album'], 'Donkey Kong Bananza (2025)')
        self.assertEqual(info['track_number'], 1)
        self.assertEqual(info['release_year'], 2025)

    def test_album_extracts_playlist_and_uses_impersonate(self):
        ie = KhinsiderAlbumIE(self.ydl)
        album_url = 'https://downloads.khinsider.com/game-soundtracks/album/test-album'
        track1_url = 'https://downloads.khinsider.com/game-soundtracks/album/test-album/01.%2520Track%2520One.mp3'
        track2_url = 'https://downloads.khinsider.com/game-soundtracks/album/test-album/02.%2520Track%2520Two.mp3'

        def fake_download(url, *args, **kwargs):
            if url == album_url:
                self.assertTrue(kwargs.get('impersonate'))
                return ALBUM_HTML
            if url == track1_url:
                return TRACK_HTML
            if url == track2_url:
                return TRACK_TWO_HTML
            raise AssertionError(f'Unexpected URL: {url}')

        with patch.object(ie, '_download_webpage', side_effect=fake_download):
            result = ie._real_extract(album_url)

        self.assertEqual(result['_type'], 'playlist')
        self.assertEqual(result['id'], 'test-album')
        self.assertEqual(result['title'], 'Donkey Kong Bananza: DK Island & Emerald Rush')
        self.assertEqual(result['release_year'], 2025)
        self.assertEqual(result['artists'], ['1-Up Studio', 'Nintendo'])
        self.assertEqual(len(result['entries']), 2)
        self.assertEqual(result['entries'][0]['track_number'], 1)
        self.assertEqual(result['entries'][0]['duration'], 266)
        self.assertEqual(result['entries'][1]['track_number'], 2)
        self.assertEqual(result['entries'][1]['duration'], 227)


if __name__ == '__main__':
    unittest.main()
