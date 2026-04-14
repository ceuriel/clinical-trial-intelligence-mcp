from __future__ import annotations

import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

from clinical_trial_intelligence_mcp.config import Settings
from clinical_trial_intelligence_mcp.server import create_app, server_health


class ConfigTests(unittest.TestCase):
    def test_csv_settings_are_split_into_lists(self) -> None:
        settings = Settings(ALLOWED_HOSTS='localhost,example.com', ALLOWED_ORIGINS='https://a.test,https://b.test')

        self.assertEqual(settings.allowed_hosts, ['localhost', 'example.com'])
        self.assertEqual(settings.allowed_origins, ['https://a.test', 'https://b.test'])


class ServerTests(unittest.TestCase):
    def test_healthz_endpoint_returns_expected_payload(self) -> None:
        with TestClient(create_app()) as client:
            response = client.get('/healthz')

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['status'], 'ok')
        self.assertEqual(payload['preferred_endpoint'], '/mcp')

    @patch('clinical_trial_intelligence_mcp.server.biomcp.is_available', return_value=False)
    def test_server_health_reports_dependency_status(self, _mock_is_available) -> None:
        payload = server_health()

        self.assertEqual(payload['name'], 'Clinical Trial Intelligence MCP')
        self.assertIn('ClinicalTrials.gov', payload['public_sources'])

    def test_mcp_initialize_round_trip(self) -> None:
        with TestClient(create_app()) as client:
            response = client.post(
                '/mcp',
                headers={
                    'Content-Type': 'application/json',
                    'Accept': 'application/json, text/event-stream',
                },
                json={
                    'jsonrpc': '2.0',
                    'id': 1,
                    'method': 'initialize',
                    'params': {
                        'protocolVersion': '2025-06-18',
                        'capabilities': {
                            'sampling': {},
                            'elicitation': {},
                            'roots': {'listChanged': True},
                        },
                        'clientInfo': {'name': 'unit-test', 'version': '1.0.0'},
                    },
                },
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['jsonrpc'], '2.0')
        self.assertIn('result', payload)


if __name__ == '__main__':
    unittest.main()
