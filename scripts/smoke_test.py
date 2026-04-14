from __future__ import annotations

import argparse
import sys

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Smoke test a deployed Clinical Trial Intelligence MCP server.')
    parser.add_argument(
        '--base-url',
        default='http://127.0.0.1:8000',
        help='Base URL for the deployment, for example https://your-service.run.app',
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    base_url = args.base_url.rstrip('/')

    with httpx.Client(timeout=20.0) as client:
        health = client.get(f'{base_url}/healthz')
        health.raise_for_status()

        initialize = client.post(
            f'{base_url}/mcp',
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
                    'clientInfo': {'name': 'smoke-test', 'version': '1.0.0'},
                },
            },
        )
        initialize.raise_for_status()
        payload = initialize.json()

    if 'result' not in payload:
        raise RuntimeError(f'Unexpected initialize response: {payload}')

    print('healthz: ok')
    print('mcp initialize: ok')
    return 0


if __name__ == '__main__':
    sys.exit(main())
