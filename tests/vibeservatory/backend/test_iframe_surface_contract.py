from __future__ import annotations

import importlib
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import vibeservatory.backend.dashboard_backend.database as dashboard_db
from vibeservatory.backend.dashboard_backend.surface_contract import load_surface_contract

REPO_ROOT = Path(__file__).resolve().parents[3]

EXPECTED_SURFACES = {
    "bardo",
    "pantheon",
    "profile",
    "chatprop",
    "trainboard",
    "diagnose",
}

EXPECTED_ROUTE_PATHS = {
    "/bardo/v1/world-state",
    "/profile/v1/policies/versions/default/data",
    "/diagnose/v1/runs",
    "/pantheon/v1/stories",
    "/chatprop/api/health",
    "/train-board/api/health",
}


def test_iframe_surface_contract_has_all_six_and_top_level_folders() -> None:
    contract = load_surface_contract()
    assert {entry.name for entry in contract} == EXPECTED_SURFACES
    assert frozenset(entry.backend_required_route for entry in contract) == EXPECTED_ROUTE_PATHS
    for entry in contract:
        surface_dir = REPO_ROOT / entry.top_level_folder
        assert surface_dir.is_dir(), f"Missing top-level surface folder: {surface_dir}"


def test_iframe_surface_contract_routes_exist_in_vibeservatory_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract = load_surface_contract()
    required_routes = frozenset(entry.backend_required_route for entry in contract)

    monkeypatch.setattr(dashboard_db, "configure_dashboard_db", lambda: None)
    sys.modules.pop("vibeservatory.backend.dashboard_backend.app", None)
    dashboard_app = importlib.import_module("vibeservatory.backend.dashboard_backend.app")

    route_paths = {route.path for route in dashboard_app.app.routes}
    assert required_routes.issubset(route_paths)
    assert dashboard_app.REQUIRED_ROUTE_PATHS == required_routes


def test_chatprop_frontend_forwards_iframe_auth_token() -> None:
    app_js = REPO_ROOT / "chatprop/src/metta/chatprop/local/frontend/static/app.js"
    node_script = textwrap.dedent(
        f"""
        const assert = require('node:assert/strict')
        const fs = require('node:fs')
        const vm = require('node:vm')

        const source = fs.readFileSync({json.dumps(str(app_js))}, 'utf8')
        const helperSource = source.slice(0, source.indexOf('function escapeHtml'))
        const sessionStorage = new Map()
        const fetchCalls = []
        const context = {{
          document: {{
            querySelector: () => null,
            cookie: '',
          }},
          window: {{
            location: {{
              hash: '#test-token',
              pathname: '/chatprop',
              search: '?branch=main',
            }},
            sessionStorage: {{
              getItem: (key) => sessionStorage.get(key) || null,
              setItem: (key, value) => sessionStorage.set(key, value),
            }},
            history: {{
              replaceState: (_state, _title, url) => {{
                context.replacedUrl = url
                context.window.location.hash = ''
              }},
            }},
          }},
          fetch: async (url, init = {{}}) => {{
            fetchCalls.push({{ url, init }})
            return {{
              ok: true,
              json: async () => ({{ ok: true }}),
              text: async () => '',
            }}
          }},
          TextDecoder,
          Uint8Array,
          replacedUrl: null,
        }}

        vm.createContext(context)
        vm.runInContext(
          helperSource + '; globalThis.fetchJsonForTest = fetchJson;'
            + 'globalThis.fetchJsonWithPayloadForTest = fetchJsonWithPayload;',
          context,
        )

        ;(async () => {{
          await context.fetchJsonForTest('/api/catalog')
          await context.fetchJsonWithPayloadForTest(
            '/api/analysis/context',
            {{ branch_names: ['main'] }},
          )

          assert.equal(sessionStorage.get('vibeservatory-auth-token'), 'test-token')
          assert.equal(context.replacedUrl, '/chatprop?branch=main')
          assert.equal(fetchCalls[0].url, '/api/catalog')
          assert.equal(fetchCalls[0].init.headers['X-Auth-Token'], 'test-token')
          assert.deepEqual(Object.fromEntries(Object.entries(fetchCalls[1].init.headers)), {{
            'X-Auth-Token': 'test-token',
            'Content-Type': 'application/json',
          }})

          sessionStorage.set('vibeservatory-auth-token', 'session-token')
          context.window.location.hash = '#bad%zz'
          context.replacedUrl = null
          await context.fetchJsonForTest('/api/catalog')
          assert.equal(fetchCalls[2].init.headers['X-Auth-Token'], 'session-token')
          assert.equal(context.replacedUrl, null)

          context.window.location.hash = '#%E0%A4'
          await context.fetchJsonForTest('/api/catalog')
          assert.equal(fetchCalls[3].init.headers['X-Auth-Token'], 'session-token')
        }})().catch((error) => {{
          console.error(error)
          process.exitCode = 1
        }})
        """
    )

    subprocess.run(
        ["node", "-e", node_script],
        check=True,
        cwd=REPO_ROOT,
        text=True,
    )
