"""A tiny local stand-in for Google's sign-in and YouTube APIs (tests only, 127.0.0.1)."""

import http.server
import json
import threading
import urllib.parse
from datetime import date, timedelta

from compago.integrations import google

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
       b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82")


class FakeGoogle:
    def __init__(self, channel="UC_test", title="Sams Kanal", videos=60):
        self.channel, self.title = channel, title
        self.video_ids = [f"vid{i:03}" for i in range(videos)]
        self.fail = None                 # e.g. "quota" or "expired" for the next data/analytics call
        self.revoked, self.calls, self.refreshes = [], [], 0
        self.access = "access-1"
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _send(self, code, payload, kind="application/json"):
                body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):                         # noqa: N802
                form = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
                if self.path.startswith("/token"):
                    if form["grant_type"] == "authorization_code":
                        ok = form["code"] == "good-code" and len(form.get("code_verifier", "")) > 40
                        return self._send(200 if ok else 400, {"access_token": fake.access, "expires_in": 3600,
                                                               "refresh_token": "refresh-1"} if ok else
                                          {"error": "invalid_grant"})
                    if form["refresh_token"] in fake.revoked:
                        return self._send(400, {"error": "invalid_grant"})
                    fake.refreshes += 1
                    fake.access = f"access-{fake.refreshes + 1}"
                    return self._send(200, {"access_token": fake.access, "expires_in": 3600})
                if self.path.startswith("/revoke"):
                    fake.revoked.append(form["token"])
                    return self._send(200, {})
                self._send(404, {})

            def do_GET(self):                          # noqa: N802
                url = urllib.parse.urlparse(self.path)
                q = dict(urllib.parse.parse_qsl(url.query))
                if url.path.startswith("/img"):
                    return self._send(200, PNG, "image/png")
                fake.calls.append(url.path)
                if self.headers.get("Authorization") != f"Bearer {fake.access}":
                    return self._send(401, {"error": {"message": "Invalid Credentials"}})
                if fake.fail == "quota":
                    return self._send(403, {"error": {"message": "The request cannot be completed because you have exceeded your quota."}})
                if fake.fail == "expired":
                    fake.revoked.append("refresh-1")
                    fake.fail = None
                    return self._send(401, {"error": {"message": "expired"}})
                self._send(200, fake.answer(url.path, q))

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.old = dict(google.ENDPOINTS)
        google.ENDPOINTS.update(auth=self.base + "/auth", token=self.base + "/token", revoke=self.base + "/revoke",
                                data=self.base + "/youtube/v3", analytics=self.base + "/v2")

    def close(self):
        google.ENDPOINTS.update(self.old)
        self.server.shutdown()
        self.server.server_close()

    def answer(self, path, q):
        if path.endswith("/channels"):
            item = {"id": self.channel}
            if q.get("part") != "id":
                item.update(snippet={"title": self.title, "description": "Technik", "customUrl": "@sam",
                                     "publishedAt": "2024-01-01T00:00:00Z",
                                     "thumbnails": {"medium": {"url": self.base + "/img/avatar"}}},
                            statistics={"subscriberCount": "1234", "viewCount": "98765", "videoCount": str(len(self.video_ids)),
                                        "hiddenSubscriberCount": False},
                            contentDetails={"relatedPlaylists": {"uploads": "UU_test"}})
            return {"items": [item]}
        if path.endswith("/playlistItems"):
            start = int(q.get("pageToken") or 0)
            page = self.video_ids[start:start + int(q["maxResults"])]
            out = {"items": [{"contentDetails": {"videoId": v}} for v in page]}
            if start + len(page) < len(self.video_ids):
                out["nextPageToken"] = str(start + len(page))
            return out
        if path.endswith("/videos"):
            items = []
            for v in q["id"].split(","):
                n = int(v[3:])
                items.append({"id": v, "snippet": {"title": f"Video {n}", "description": f"Beschreibung {n}",
                                                   "publishedAt": (date(2026, 11, 1) - timedelta(days=7 * n)).isoformat()
                                                   + "T12:00:00Z", "thumbnails": {"medium": {"url": self.base + f"/img/{v}"}}},
                              "statistics": {"viewCount": str(1000 - n * 10), "likeCount": str(50 - n // 2),
                                             "commentCount": str(n % 7)},
                              "contentDetails": {"duration": "PT8M3S"},
                              "status": {"privacyStatus": "private" if n == 0 else "public", "uploadStatus": "processed",
                                         **({"publishAt": "2026-12-24T18:00:00Z"} if n == 0 else {})}})
            return {"items": items}
        if path.endswith("/reports"):
            start, end = date.fromisoformat(q["startDate"]), date.fromisoformat(q["endDate"])
            metrics, dim = q["metrics"].split(","), q["dimensions"]
            heads = [{"name": dim}] + [{"name": m} for m in metrics]
            if dim == "day":
                rows, day = [], start
                while day <= end:
                    i = (day - date(2024, 1, 1)).days
                    values = {"views": 100 + i % 30, "estimatedMinutesWatched": 300.5, "averageViewDuration": 180,
                              "subscribersGained": 3, "subscribersLost": 1, "likes": 8, "comments": 2, "shares": 1}
                    rows.append([day.isoformat()] + [values[m] for m in metrics])
                    day += timedelta(days=1)
                return {"columnHeaders": heads, "rows": rows}
            if dim == "video":
                rows = [[v, 500 - i * 5, 900.0, 200, 20, 3, 1] for i, v in enumerate(self.video_ids[:int(q["maxResults"])])]
                return {"columnHeaders": heads, "rows": rows}
            if dim == "elapsedVideoTimeRatio":
                return {"columnHeaders": heads, "rows": [[i / 10, 1 - i / 15] for i in range(1, 11)]}
        return {}

    def consent(self, sign_in, allow=True):
        """What Google's page does after Sam clicks "Zulassen": call Compago back."""
        import urllib.request
        query = {"state": sign_in.state, **({"code": "good-code"} if allow else {"error": "access_denied"})}
        with urllib.request.urlopen(sign_in.redirect + "/?" + urllib.parse.urlencode(query), timeout=5) as answer:
            return answer.read().decode()
