"""Real-time WebSocket connection hub for auctions and dashboards."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._dashboard: set[WebSocket] = set()
        self._auctions: dict[str, set[WebSocket]] = defaultdict(set)
        self._conferences: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect_dashboard(self, ws: WebSocket) -> None:
        await ws.accept()
        self._dashboard.add(ws)

    def disconnect_dashboard(self, ws: WebSocket) -> None:
        self._dashboard.discard(ws)

    async def connect_auction(self, auction_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._auctions[auction_id].add(ws)

    def disconnect_auction(self, auction_id: str, ws: WebSocket) -> None:
        self._auctions[auction_id].discard(ws)
        if not self._auctions[auction_id]:
            self._auctions.pop(auction_id, None)

    async def connect_conference(self, conference_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._conferences[conference_id].add(ws)

    def disconnect_conference(self, conference_id: str, ws: WebSocket) -> None:
        self._conferences[conference_id].discard(ws)
        if not self._conferences[conference_id]:
            self._conferences.pop(conference_id, None)

    async def broadcast_dashboard(self, event: str, payload: dict[str, Any]) -> None:
        msg = json.dumps({"event": event, "data": payload}, default=str)
        dead: list[WebSocket] = []
        for ws in list(self._dashboard):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._dashboard.discard(ws)

    async def broadcast_auction(self, auction_id: str, event: str, payload: dict[str, Any]) -> None:
        msg = json.dumps({"event": event, "auction_id": auction_id, "data": payload}, default=str)
        dead: list[WebSocket] = []
        for ws in list(self._auctions.get(auction_id, set())):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._auctions[auction_id].discard(ws)
        await self.broadcast_dashboard(event, {"auction_id": auction_id, **payload})

    async def broadcast_conference(self, conference_id: str, event: str, payload: dict[str, Any]) -> None:
        msg = json.dumps({"event": event, "conference_id": conference_id, "data": payload}, default=str)
        dead: list[WebSocket] = []
        for ws in list(self._conferences.get(conference_id, set())):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._conferences[conference_id].discard(ws)
        await self.broadcast_dashboard(event, {"conference_id": conference_id, **payload})


ws_manager = ConnectionManager()
