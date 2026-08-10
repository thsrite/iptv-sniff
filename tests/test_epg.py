import gzip
import unittest
from unittest.mock import Mock, patch

import requests

import main


EPG_XML = b'<?xml version="1.0" encoding="utf-8"?><tv><channel id="1" /></tv>'


class EpgTestCase(unittest.TestCase):
    def setUp(self):
        self.original_channels = main.tv_channels
        self.original_groups = main.groups
        main.tv_channels = {}
        main.groups = {}
        self.client = main.app.test_client()

    def tearDown(self):
        main.tv_channels = self.original_channels
        main.groups = self.original_groups

    @patch.object(main, "load_config")
    def test_m3u_uses_public_epg_url_without_modifying_it(self, load_config):
        load_config.return_value = {
            "epg_url": "https://upstream.example/guide.xml.gz",
            "epg_public_url": "https://epg.example.com",
        }

        content = main.generate_m3u_content()

        self.assertEqual(
            content,
            '#EXTM3U url-tvg="https://epg.example.com"\n\n',
        )

    @patch.object(main.requests, "get")
    @patch.object(main, "load_config")
    def test_epg_decompresses_gzip_and_returns_xml(self, load_config, requests_get):
        load_config.return_value = {
            "epg_url": "https://upstream.example/guide.xml.gz",
        }
        upstream = Mock()
        upstream.content = gzip.compress(EPG_XML)
        requests_get.return_value = upstream

        response = self.client.get("/epg")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "application/xml; charset=utf-8")
        self.assertEqual(response.data, EPG_XML)
        requests_get.assert_called_once_with(
            "https://upstream.example/guide.xml.gz",
            timeout=60,
        )

    @patch.object(main.requests, "get")
    @patch.object(main, "load_config")
    def test_epg_accepts_uncompressed_xml(self, load_config, requests_get):
        load_config.return_value = {
            "epg_url": "https://upstream.example/guide.xml",
        }
        upstream = Mock()
        upstream.content = EPG_XML
        requests_get.return_value = upstream

        response = self.client.get("/epg")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "application/xml; charset=utf-8")
        self.assertEqual(response.data, EPG_XML)

    @patch.object(main.requests, "get")
    @patch.object(main, "load_config")
    def test_epg_rejects_invalid_xml(self, load_config, requests_get):
        load_config.return_value = {
            "epg_url": "https://upstream.example/guide.xml.gz",
        }
        upstream = Mock()
        upstream.content = gzip.compress(b"not xml")
        requests_get.return_value = upstream

        response = self.client.get("/epg")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.content_type, "application/xml; charset=utf-8")

    @patch.object(main.requests, "get")
    @patch.object(main, "load_config")
    def test_epg_rejects_non_xmltv_document(self, load_config, requests_get):
        load_config.return_value = {
            "epg_url": "https://upstream.example/guide.xml",
        }
        upstream = Mock()
        upstream.content = b"<html></html>"
        requests_get.return_value = upstream

        response = self.client.get("/epg")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.content_type, "application/xml; charset=utf-8")

    @patch.object(main.requests, "get")
    @patch.object(main, "load_config")
    def test_epg_rejects_malformed_gzip(self, load_config, requests_get):
        load_config.return_value = {
            "epg_url": "https://upstream.example/guide.xml.gz",
        }
        upstream = Mock()
        upstream.content = b"\x1f\x8bnot a complete gzip stream"
        requests_get.return_value = upstream

        response = self.client.get("/epg")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.content_type, "application/xml; charset=utf-8")

    @patch.object(main, "load_config", return_value={})
    def test_epg_returns_service_unavailable_without_upstream(self, load_config):
        response = self.client.get("/epg")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content_type, "application/xml; charset=utf-8")

    @patch.object(main.requests, "get")
    @patch.object(main, "load_config")
    def test_epg_returns_bad_gateway_when_upstream_fails(
        self,
        load_config,
        requests_get,
    ):
        load_config.return_value = {
            "epg_url": "https://upstream.example/guide.xml.gz",
        }
        requests_get.side_effect = requests.Timeout("upstream timed out")

        response = self.client.get("/epg")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.content_type, "application/xml; charset=utf-8")


if __name__ == "__main__":
    unittest.main()
