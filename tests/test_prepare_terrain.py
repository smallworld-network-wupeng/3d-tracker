import http.client
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from prepare_terrain import TERRARIUM_MAX_LEVEL, download_tile, effective_max_level, tile_list


class _Response:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.content


class PrepareTerrainTests(unittest.TestCase):
    def test_max_level_is_capped_at_available_terrarium_pyramid(self):
        self.assertEqual(effective_max_level(16), TERRARIUM_MAX_LEVEL)
        tiles = tile_list([106.5, 29.5, 106.5, 29.5], 16, padding=0)
        self.assertEqual(max(level for level, _x, _y in tiles), TERRARIUM_MAX_LEVEL)

    def test_download_retries_a_transient_disconnect(self):
        png = b"\x89PNG\r\n\x1a\n" + (b"x" * 128)
        with tempfile.TemporaryDirectory() as temporary:
            with ExitStack() as stack:
                urlopen = stack.enter_context(patch(
                    "prepare_terrain.urllib.request.urlopen",
                    side_effect=[http.client.RemoteDisconnected(), _Response(png)],
                ))
                sleep = stack.enter_context(patch("prepare_terrain.time.sleep"))
                stack.enter_context(patch("prepare_terrain.random.uniform", return_value=0))
                downloaded = download_tile((14, 1, 2), Path(temporary))

            self.assertTrue(downloaded)
            self.assertEqual(urlopen.call_count, 2)
            sleep.assert_called_once_with(0.5)
            self.assertEqual((Path(temporary) / "14/1/2.png").read_bytes(), png)


if __name__ == "__main__":
    unittest.main()
