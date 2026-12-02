import json
import socket
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.cookies import SimpleCookie
from pathlib import Path
from threading import Barrier, Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

import uvicorn

import server


@contextmanager
def live_server():
    instance = uvicorn.Server(uvicorn.Config(server.app, log_level="error"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        thread = Thread(target=instance.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not instance.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Test server failed to start")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{port}"
        finally:
            instance.should_exit = True
            thread.join(timeout=5)


def request(base, path, payload=None, cookie=None):
    headers = {"Cookie": cookie} if cookie else {}
    kwargs = {"headers": headers}
    if payload is not None:
        kwargs["data"] = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    try:
        with urlopen(Request(base + path, **kwargs), timeout=5) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        with error:
            return error.code, json.load(error)


def sign_in(base, action, username):
    payload = {"username": username, "password": "demo-password"}
    req = Request(base + "/api/account/" + action, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with urlopen(req, timeout=5) as response:
        cookies = SimpleCookie(response.headers["Set-Cookie"])
        session = cookies[server.SESSION_COOKIE]
        assert session["httponly"]
        return f"{session.key}={session.value}"


class ReservationTest(unittest.TestCase):
    def test_last_place_retry_and_restart(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            server, "DATABASE", Path(folder) / "test.sqlite3"
        ):
            with live_server() as base:
                status, slots = request(base, "/api/slots")
                self.assertEqual(status, 200)
                slot = next(item for item in slots if item["remaining"] == 1)
                payload = {"slot_id": slot["id"], "quantity": 1}
                post = "/api/reservations"
                self.assertEqual(request(base, post, {**payload, "request_id": str(uuid4())})[0], 401)
                self.assertEqual(request(base, post)[0], 401)
                first = sign_in(base, "register", "visitor1")
                second = sign_in(base, "register", "visitor2")

                def submit(data, cookie=first):
                    return request(base, post, data, cookie)

                invalid = {**payload, "quantity": 0, "request_id": str(uuid4())}
                self.assertEqual(submit(invalid)[0], 422)
                too_many = {**invalid, "quantity": 2}
                self.assertEqual(submit(too_many)[0], 409)
                attempts = [{**payload, "request_id": str(uuid4())} for _ in range(2)]
                start = Barrier(2, timeout=5)

                def compete(attempt):
                    data, cookie = attempt
                    start.wait()
                    return submit(data, cookie)

                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(compete, zip(attempts, [first, second])))
                self.assertEqual(sorted(status for status, _ in results), [201, 409])
                winner = next(i for i, (status, _) in enumerate(results) if status == 201)
                reservation = results[winner][1]
                detail = f"{post}/{reservation['code']}"
                owner, other = (first, second) if winner == 0 else (second, first)
                self.assertEqual(submit(attempts[winner], owner), (201, reservation))
                self.assertEqual(submit(attempts[winner], other)[0], 409)
                self.assertEqual(submit({**attempts[winner], "quantity": 2}, owner)[0], 409)
                self.assertEqual(request(base, post, cookie=owner), (200, [reservation]))
                self.assertEqual(request(base, post, cookie=other), (200, []))
                self.assertEqual(request(base, detail, cookie=owner), (200, reservation))
                self.assertEqual(request(base, detail, cookie=other)[0], 404)
                self.assertEqual(request(base, detail)[0], 404)
                self.assertEqual(request(base, f"{post}/{uuid4()}")[0], 404)

            with live_server() as base:
                authenticated = sign_in(base, "login", f"visitor{winner + 1}")
                self.assertEqual(request(base, post, cookie=authenticated), (200, [reservation]))
                logout = Request(base + "/api/account/logout", headers={"Cookie": authenticated}, method="POST")
                with urlopen(logout, timeout=5) as response:
                    self.assertEqual(response.status, 204)
                self.assertEqual(request(base, post, cookie=authenticated)[0], 401)
                _, slots = request(base, "/api/slots")
                self.assertEqual(next(item for item in slots if item["id"] == slot["id"])["remaining"], 0)


class CatalogTest(unittest.TestCase):
    def test_search_permissions_save_conflict_and_restart(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            server, "DATABASE", Path(folder) / "catalog.sqlite3"
        ):
            path = "/api/species"
            with live_server() as base:
                status, catalog = request(base, path)
                self.assertEqual(status, 200)
                self.assertEqual(len(catalog["items"]), 13)
                self.assertFalse(catalog["can_edit"])
                status, matching = request(base, path + "?q=Mobula")
                self.assertEqual(status, 200)
                self.assertEqual([record["id"] for record in matching["items"]], ["giant-manta"])
                record = matching["items"][0]
                filtered_path = path + "?" + urlencode({"location": record["location"], "q": "manta"})
                self.assertEqual(request(base, filtered_path)[1]["items"], [record])

                ordinary = sign_in(base, "register", "regular_visitor")
                editor = sign_in(base, "register", "catalog_editor")
                self.assertTrue(server.grant_species_editor("catalog_editor"))
                self.assertTrue(request(base, path, cookie=editor)[1]["can_edit"])
                self.assertFalse(request(base, path, cookie=ordinary)[1]["can_edit"])

                item_url = base + path + "/" + record["id"]

                def put(payload, cookie=None):
                    headers = {"Content-Type": "application/json"}
                    if cookie:
                        headers["Cookie"] = cookie
                    req = Request(item_url, json.dumps(payload).encode(), headers, method="PUT")
                    try:
                        with urlopen(req, timeout=5) as response:
                            return response.status, json.load(response)
                    except HTTPError as error:
                        with error:
                            return error.code, json.load(error)

                update = {**record, "description": "馆内导览介绍"}
                self.assertEqual(put(update)[0], 401)
                self.assertEqual(put(update, ordinary)[0], 403)
                self.assertEqual(put({**update, "rarity": 6}, editor)[0], 422)
                status, saved = put(update, editor)
                self.assertEqual(status, 200)
                self.assertEqual(saved["version"], record["version"] + 1)
                self.assertEqual(saved["description"], update["description"])
                self.assertEqual(put(record, editor)[0], 409)

            with live_server() as base:
                self.assertEqual(request(base, path + "?q=Mobula")[1]["items"], [saved])
