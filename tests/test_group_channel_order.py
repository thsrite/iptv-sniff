import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import main
from db import SQLiteDatabase


def make_channel(name, resolution='1920x1080'):
    return {
        'name': name,
        'resolution': resolution,
        'connectivity': 'online',
        'url': f'http://example/{name}',
        'test_status': 'success',
    }


class GroupChannelReorderApiTestCase(unittest.TestCase):
    def setUp(self):
        self.original_channels = main.tv_channels
        self.original_groups = main.groups
        main.tv_channels = {}
        main.groups = {
            'g1': {
                'name': 'Group 1',
                'sort_order': 1,
                'channels': ['10.0.0.1', '10.0.0.2', '10.0.0.3'],
            },
            'g2': {
                'name': 'Group 2',
                'sort_order': 2,
                'channels': [],
            },
        }
        self.client = main.app.test_client()

    def tearDown(self):
        main.tv_channels = self.original_channels
        main.groups = self.original_groups

    def test_reorder_updates_group_order_and_saves(self):
        with patch.object(main, 'save_groups') as save_groups:
            response = self.client.post(
                '/api/groups/g1/channels/reorder',
                json={'channels': ['10.0.0.3', '10.0.0.1', '10.0.0.2']},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['status'], 'success')
        self.assertEqual(
            main.groups['g1']['channels'],
            ['10.0.0.3', '10.0.0.1', '10.0.0.2'],
        )
        save_groups.assert_called_once()

    def test_reorder_ignores_unknown_and_duplicate_channels(self):
        with patch.object(main, 'save_groups'):
            response = self.client.post(
                '/api/groups/g1/channels/reorder',
                json={'channels': ['10.0.0.3', '10.9.9.9', '10.0.0.3']},
            )

        self.assertEqual(response.status_code, 200)
        # Channels missing from the request keep their relative order at the end
        self.assertEqual(
            main.groups['g1']['channels'],
            ['10.0.0.3', '10.0.0.1', '10.0.0.2'],
        )

    def test_reorder_does_not_affect_other_groups(self):
        main.groups['g2']['channels'] = ['10.0.0.2']

        with patch.object(main, 'save_groups'):
            self.client.post(
                '/api/groups/g1/channels/reorder',
                json={'channels': ['10.0.0.3', '10.0.0.2', '10.0.0.1']},
            )

        self.assertEqual(main.groups['g2']['channels'], ['10.0.0.2'])

    def test_reorder_requires_non_empty_order(self):
        with patch.object(main, 'save_groups') as save_groups:
            response = self.client.post(
                '/api/groups/g1/channels/reorder',
                json={'channels': []},
            )

        self.assertEqual(response.status_code, 400)
        save_groups.assert_not_called()

    def test_reorder_unknown_group_returns_404(self):
        response = self.client.post(
            '/api/groups/missing/channels/reorder',
            json={'channels': ['10.0.0.1']},
        )

        self.assertEqual(response.status_code, 404)

    def test_reorder_accepts_order_alias(self):
        with patch.object(main, 'save_groups'):
            response = self.client.post(
                '/api/groups/g1/channels/reorder',
                json={'order': ['10.0.0.2', '10.0.0.3', '10.0.0.1']},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            main.groups['g1']['channels'],
            ['10.0.0.2', '10.0.0.3', '10.0.0.1'],
        )


class ChannelOrderSortingTestCase(unittest.TestCase):
    def setUp(self):
        self.original_channels = main.tv_channels
        self.original_groups = main.groups
        main.groups = {
            'g1': {
                'name': 'Group 1',
                'sort_order': 1,
                'channels': ['10.0.0.3', '10.0.0.1', '10.0.0.2'],
            },
        }
        main.tv_channels = {
            '10.0.0.1': make_channel('CCTV1', '3840x2160'),
            '10.0.0.2': make_channel('CCTV2', '1920x1080'),
            '10.0.0.3': make_channel('CCTV3', '1280x720'),
            '10.0.0.9': make_channel('Ungrouped', '3840x2160'),
        }
        self.client = main.app.test_client()

    def tearDown(self):
        main.tv_channels = self.original_channels
        main.groups = self.original_groups

    def test_channel_list_follows_manual_order_within_group(self):
        response = self.client.get('/api/channels')

        ips = [c['ip'] for c in response.get_json()['channels']]
        self.assertEqual(ips, ['10.0.0.3', '10.0.0.1', '10.0.0.2', '10.0.0.9'])

    def test_group_filtered_channel_list_uses_that_groups_order(self):
        main.groups['g2'] = {
            'name': 'Group 2',
            'sort_order': 2,
            'channels': ['10.0.0.1', '10.0.0.2'],
        }

        response = self.client.get('/api/channels?group=g2')

        ips = [c['ip'] for c in response.get_json()['channels']]
        self.assertEqual(ips, ['10.0.0.1', '10.0.0.2'])

    @patch.object(main, 'load_config', return_value={})
    def test_m3u_export_follows_manual_order(self, load_config):
        content = main.generate_m3u_content()

        urls = [
            line for line in content.splitlines()
            if line and not line.startswith('#')
        ]
        self.assertEqual(
            urls,
            [
                'http://example/CCTV3',
                'http://example/CCTV1',
                'http://example/CCTV2',
                'http://example/Ungrouped',
            ],
        )


class SQLiteGroupOrderPersistenceTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, 'iptv.db')
        self.db = SQLiteDatabase({'database': {'sqlite_path': self.db_path}})

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_group_channel_order_persists(self):
        groups = {
            'g1': {
                'name': 'G1',
                'sort_order': 1,
                'channels': ['10.0.0.3', '10.0.0.1', '10.0.0.2'],
            },
            'g2': {
                'name': 'G2',
                'sort_order': 2,
                'channels': ['10.0.0.2', '10.0.0.1'],
            },
        }
        self.db.save_groups(groups)

        loaded = self.db.get_all_groups()
        self.assertEqual(loaded['g1']['channels'], ['10.0.0.3', '10.0.0.1', '10.0.0.2'])
        self.assertEqual(loaded['g2']['channels'], ['10.0.0.2', '10.0.0.1'])

        # Re-save in a new order (what the reorder API does via save_groups)
        groups['g1']['channels'] = ['10.0.0.2', '10.0.0.3', '10.0.0.1']
        self.db.save_groups(groups)

        loaded = self.db.get_all_groups()
        self.assertEqual(loaded['g1']['channels'], ['10.0.0.2', '10.0.0.3', '10.0.0.1'])

    def test_migrates_legacy_channel_groups_table(self):
        legacy_path = os.path.join(self.tmpdir.name, 'legacy.db')
        conn = sqlite3.connect(legacy_path)
        conn.execute('CREATE TABLE groups (id TEXT PRIMARY KEY, name TEXT, sort_order INTEGER)')
        conn.execute(
            'CREATE TABLE channel_groups ('
            'channel_ip TEXT, group_id TEXT, '
            'PRIMARY KEY (channel_ip, group_id))'
        )
        conn.execute("INSERT INTO groups VALUES ('g1', 'G1', 1)")
        for ip in ('10.0.0.2', '10.0.0.1'):
            conn.execute('INSERT INTO channel_groups VALUES (?, ?)', (ip, 'g1'))
        conn.commit()
        conn.close()

        db = SQLiteDatabase({'database': {'sqlite_path': legacy_path}})

        # Existing rows keep their previous order via the rowid fallback
        self.assertEqual(db.get_all_groups()['g1']['channels'], ['10.0.0.2', '10.0.0.1'])


if __name__ == '__main__':
    unittest.main()
