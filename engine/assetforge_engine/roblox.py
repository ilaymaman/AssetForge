"""Milestone 9: Roblox Studio integration.

- Pairing: the desktop app shows a short-lived 6-digit code; the Studio plugin exchanges it for a *scoped* plugin token.
  Plugin tokens can only reach /roblox/plugin/* (read the library, fetch mesh/texture payloads, *request* uploads).
  Only the hash is stored; tokens are revocable from the app.
- Payloads: GLB geometry converted to studs / Roblox axes and packed as base64 little-endian buffers that the plugin
  feeds into EditableMesh; PNG maps decoded (pure Python) and resampled to RGBA buffers for EditableImage.
- Open Cloud: uploads a version's GLB as a Model asset (POST /assets/v1/assets, x-api-key) and polls the operation.
  Every upload needs an explicit approval in the desktop app — a plugin request alone never publishes anything.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import struct
import threading
import time
import uuid
import zlib
from array import array
from pathlib import Path
from typing import Any, Callable

from .db import Database

METERS_PER_STUD = 0.28  # Roblox creator docs: "1 stud = 28 cm"
PAIR_TTL_S = 300
PAIR_MAX_ATTEMPTS = 5
OPEN_CLOUD = "https://apis.roblox.com/assets/v1"
UPLOAD_LIMIT_BYTES = 20 * 1024 * 1024  # Open Cloud: 20 MB per model file

class RobloxError(RuntimeError):
    pass


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------------------------------------- GLB
_COMP = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_glb(path: Path) -> list[dict[str, list]]:
    """Minimal glTF-binary reader: returns triangle primitives (positions, normals, uvs, indices) in world space.
    Only translation/rotation/scale node transforms are needed for our exports (single mesh at the origin)."""
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise RobloxError("Not a GLB file")
    off, gltf, binchunk = 12, None, b""
    while off < len(data):
        length, ctype = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + length]
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk)
        elif ctype == 0x004E4942:
            binchunk = chunk
        off += 8 + length
    if gltf is None:
        raise RobloxError("GLB has no JSON chunk")

    def accessor(i: int) -> list:
        acc = gltf["accessors"][i]
        norm = acc.get("normalized") and acc["componentType"] in (5121, 5123)
        scale = 1 / (255 if acc["componentType"] == 5121 else 65535) if norm else None
        view = gltf["bufferViews"][acc["bufferView"]]
        fmt, size = _COMP[acc["componentType"]]
        n = _NCOMP[acc["type"]]
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        stride = view.get("byteStride") or size * n
        out = []
        for k in range(acc["count"]):
            out.extend(struct.unpack_from("<" + fmt * n, binchunk, start + k * stride))
        return [x * scale for x in out] if scale else out

    materials = gltf.get("materials", [])

    def base_color(mi) -> list[float]:
        if mi is None or mi >= len(materials):
            return [0.8, 0.8, 0.8, 1.0]
        return list((materials[mi].get("pbrMetallicRoughness") or {}).get("baseColorFactor", [1, 1, 1, 1]))

    prims = []
    meshes_done = set()
    for node in gltf.get("nodes", []):
        if "mesh" not in node or node["mesh"] in meshes_done:
            continue
        meshes_done.add(node["mesh"])
        t = node.get("translation", [0, 0, 0])
        s = node.get("scale", [1, 1, 1])
        for p in gltf["meshes"][node["mesh"]]["primitives"]:
            if p.get("mode", 4) != 4:
                continue
            a = p["attributes"]
            pos = accessor(a["POSITION"])
            pos = [pos[i] * s[i % 3] + t[i % 3] for i in range(len(pos))]
            nrm = accessor(a["NORMAL"]) if "NORMAL" in a else []
            uv = accessor(a["TEXCOORD_0"]) if "TEXCOORD_0" in a else []
            idx = accessor(p["indices"]) if "indices" in p else list(range(len(pos) // 3))
            col = accessor(a["COLOR_0"]) if "COLOR_0" in a else []
            ncol = _NCOMP[gltf["accessors"][a["COLOR_0"]]["type"]] if col else 0
            prims.append({"positions": pos, "normals": nrm, "uvs": uv, "indices": idx, "material": p.get("material"),
                          "colors": col, "color_components": ncol, "base_color": base_color(p.get("material")),
                          "material_name": (materials[p["material"]].get("name") if p.get("material") is not None and p["material"] < len(materials) else None) or "default",
                          "metallic": (materials[p["material"]].get("pbrMetallicRoughness") or {}).get("metallicFactor", 1.0) if p.get("material") is not None and p["material"] < len(materials) else 0.0,
                          "roughness": (materials[p["material"]].get("pbrMetallicRoughness") or {}).get("roughnessFactor", 1.0) if p.get("material") is not None and p["material"] < len(materials) else 1.0,
                          "textured": bool(p.get("material") is not None and p["material"] < len(materials)
                                           and (materials[p["material"]].get("pbrMetallicRoughness") or {}).get("baseColorTexture"))})
    if not prims:
        raise RobloxError("GLB contains no triangle meshes")
    return prims


def _b64(arr: array) -> str:
    if arr.itemsize and struct.pack("=H", 1) != struct.pack("<H", 1):  # pragma: no cover - big-endian hosts
        arr.byteswap()
    return base64.b64encode(arr.tobytes()).decode("ascii")


def mesh_payload(glb: Path, studs_per_meter: float = 1 / METERS_PER_STUD) -> dict[str, Any]:
    """Convert a GLB into an EditableMesh payload.

    glTF is Y-up/+Z-front (Blender -Y front → +Z). Roblox is Y-up with -Z as the LookVector, so we rotate 180° about Y
    (x, z → -x, -z) to make the asset face the part's front, and convert metres to studs. Winding is preserved by a
    rotation, so triangles stay counter-clockwise (Roblox front faces)."""
    prims = read_glb(glb)
    P, N, U, I = array("f"), array("f"), array("f"), array("I")
    C = bytearray()  # sRGB RGBA8 per vertex: material base colour x vertex colour (EditableMesh AddColor)
    textured = any(p["textured"] for p in prims)
    base = 0
    groups = []
    for p in prims:
        groups.append({"material": p["material_name"], "color": [_srgb8(x) for x in p["base_color"][:3]],
                       "metallic": round(float(p["metallic"]), 3), "roughness": round(float(p["roughness"]), 3), "textured": p["textured"],
                       "vertex_start": base, "vertex_count": len(p["positions"]) // 3, "index_start": len(I), "index_count": len(p["indices"])})
        pos, nrm, uv = p["positions"], p["normals"], p["uvs"]
        n = len(pos) // 3
        bc, col, nc = p["base_color"], p["colors"], p["color_components"]
        for v in range(n):
            x, y, z = pos[3 * v: 3 * v + 3]
            P.extend((-x * studs_per_meter, y * studs_per_meter, -z * studs_per_meter))
            if nrm:
                nx, ny, nz = nrm[3 * v: 3 * v + 3]
                N.extend((-nx, ny, -nz))
            else:
                N.extend((0.0, 1.0, 0.0))
            U.extend(uv[2 * v: 2 * v + 2] if uv else (0.0, 0.0))
            rgba = [bc[0], bc[1], bc[2], bc[3] if len(bc) > 3 else 1.0]
            if col:
                vc = col[nc * v: nc * v + nc]
                for k in range(3):
                    rgba[k] *= vc[k]
                if nc == 4:
                    rgba[3] *= vc[3]
            C.extend(_srgb8(x) for x in rgba[:3])
            C.append(max(0, min(255, round(rgba[3] * 255))))
        I.extend(i + base for i in p["indices"])
        base += n
    xs, ys, zs = P[0::3], P[1::3], P[2::3]
    size = [round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4), round(max(zs) - min(zs), 4)]
    return {
        "format": "assetforge-mesh/1", "unit": "stud", "studs_per_meter": studs_per_meter, "front": "-Z",
        "vertex_count": len(P) // 3, "triangle_count": len(I) // 3, "size": size,
        "bbox_min": [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
        "textured": textured, "groups": groups,
        "positions": _b64(P), "normals": _b64(N), "uvs": _b64(U), "indices": _b64(I),
        "colors": base64.b64encode(bytes(C)).decode("ascii"),
    }


def _srgb8(linear: float) -> int:
    x = max(0.0, min(1.0, linear))
    s = x * 12.92 if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
    return max(0, min(255, round(s * 255)))


# ---------------------------------------------------------------------------------------------------------- PNG
def decode_png(data: bytes) -> tuple[int, int, bytearray]:
    """Decode an 8-bit, non-interlaced PNG (gray/gray-alpha/RGB/RGBA/palette) into RGBA bytes."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise RobloxError("Not a PNG file")
    off, idat, plte, trns = 8, bytearray(), b"", b""
    w = h = depth = ctype = interlace = 0
    while off < len(data):
        length, tag = struct.unpack_from(">I4s", data, off)
        body = data[off + 8: off + 8 + length]
        if tag == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif tag == b"PLTE":
            plte = body
        elif tag == b"tRNS":
            trns = body
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
        off += 12 + length
    if depth != 8 or interlace:
        raise RobloxError(f"Unsupported PNG (bit depth {depth}, interlace {interlace})")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    stride = w * channels
    raw = zlib.decompress(bytes(idat))
    prev = bytearray(stride)
    pixels = bytearray(w * h * channels)
    pos = 0
    for y in range(h):
        f = raw[pos]
        line = bytearray(raw[pos + 1: pos + 1 + stride])
        pos += 1 + stride
        if f == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 255
        elif f == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif f == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        pixels[y * stride:(y + 1) * stride] = line
        prev = line
    if ctype == 6:
        return w, h, pixels
    out = bytearray(w * h * 4)
    for i in range(w * h):
        if ctype == 2:
            r, g, b = pixels[3 * i: 3 * i + 3]
            a = 255
        elif ctype == 0:
            r = g = b = pixels[i]
            a = 255
        elif ctype == 4:
            r = g = b = pixels[2 * i]
            a = pixels[2 * i + 1]
        else:
            k = pixels[i]
            r, g, b = plte[3 * k: 3 * k + 3]
            a = trns[k] if k < len(trns) else 255
        out[4 * i: 4 * i + 4] = bytes((r, g, b, a))
    return w, h, out


def resample(w: int, h: int, rgba: bytearray, size: int) -> tuple[int, int, bytearray]:
    """Box-filter downscale (or nearest upscale) to fit `size` on the long edge."""
    if max(w, h) <= size:
        return w, h, rgba
    scale = max(w, h) / size
    nw, nh = max(1, round(w / scale)), max(1, round(h / scale))
    out = bytearray(nw * nh * 4)
    for y in range(nh):
        y0, y1 = int(y * h / nh), max(int(y * h / nh) + 1, int((y + 1) * h / nh))
        for x in range(nw):
            x0, x1 = int(x * w / nw), max(int(x * w / nw) + 1, int((x + 1) * w / nw))
            acc = [0, 0, 0, 0]
            for yy in range(y0, y1):
                row = yy * w
                for xx in range(x0, x1):
                    o = 4 * (row + xx)
                    acc[0] += rgba[o]; acc[1] += rgba[o + 1]; acc[2] += rgba[o + 2]; acc[3] += rgba[o + 3]
            cnt = (y1 - y0) * (x1 - x0)
            o = 4 * (y * nw + x)
            out[o: o + 4] = bytes(v // cnt for v in acc)
    return nw, nh, out


def image_payload(png: Path, size: int, cache_dir: Path) -> dict[str, Any]:
    """RGBA buffer for EditableImage:WritePixelsBuffer, cached per (file, mtime, size)."""
    st = png.stat()
    key = hashlib.sha1(f"{png.resolve()}|{st.st_mtime_ns}|{size}".encode()).hexdigest()[:20]
    cached = cache_dir / f"{key}.json"
    if cached.is_file():
        return json.loads(cached.read_text("utf-8"))
    w, h, rgba = decode_png(png.read_bytes())
    w, h, rgba = resample(w, h, rgba, size)
    out = {"format": "rgba8", "width": w, "height": h, "pixels": base64.b64encode(bytes(rgba)).decode("ascii")}
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(out), "utf-8")
    return out


# --------------------------------------------------------------------------------------------------- Open Cloud
class OpenCloud:
    """Roblox Open Cloud Assets API (beta). `client` is an httpx.Client (injectable for tests)."""

    def __init__(self, api_key: str, creator_type: str, creator_id: str, client=None):
        import httpx
        if creator_type not in ("user", "group") or not str(creator_id).isdigit():
            raise RobloxError("Set the Roblox creator (user or group id) first.")
        self.key, self.creator_type, self.creator_id = api_key, creator_type, str(creator_id)
        self.client = client or httpx.Client(timeout=60)

    def create_model(self, file: Path, name: str, description: str) -> str:
        size = file.stat().st_size
        if size > UPLOAD_LIMIT_BYTES:
            raise RobloxError(f"{file.name} is {size / 1e6:.1f} MB — Open Cloud accepts up to 20 MB")
        creator = {"userId" if self.creator_type == "user" else "groupId": self.creator_id}
        request = {"assetType": "Model", "displayName": name[:50], "description": description[:1000],
                   "creationContext": {"creator": creator}}
        ctype = "model/gltf-binary" if file.suffix == ".glb" else "model/fbx"
        r = self.client.post(f"{OPEN_CLOUD}/assets", headers={"x-api-key": self.key},
                             data={"request": json.dumps(request)}, files={"fileContent": (file.name, file.read_bytes(), ctype)})
        if r.status_code >= 400:
            raise RobloxError(f"Open Cloud rejected the upload ({r.status_code}): {r.text[:300]}")
        path = r.json().get("path", "")
        if not path.startswith("operations/"):
            raise RobloxError(f"Unexpected Open Cloud response: {r.text[:300]}")
        return path.split("/", 1)[1]

    def operation(self, op_id: str) -> dict:
        r = self.client.get(f"{OPEN_CLOUD}/operations/{op_id}", headers={"x-api-key": self.key})
        if r.status_code >= 400:
            raise RobloxError(f"Open Cloud operation lookup failed ({r.status_code}): {r.text[:300]}")
        return r.json()


# ------------------------------------------------------------------------------------------------------ bridge
class RobloxBridge:
    def __init__(self, db: Database, cache_dir: Path, publish: Callable[[dict], None] = lambda e: None):
        self.db, self.cache_dir, self.publish = db, cache_dir, publish
        self._pair: dict[str, Any] | None = None
        self._lock = threading.Lock()
        self.cloud_factory: Callable[[], OpenCloud] | None = None
        self.poll_interval = 3.0
        self.poll_timeout = 600.0

    # ---- pairing
    def new_pairing_code(self) -> dict:
        with self._lock:
            code = f"{secrets.randbelow(1_000_000):06d}"
            self._pair = {"code": code, "expires": time.time() + PAIR_TTL_S, "attempts": 0}
            return {"code": code, "expires_at": self._pair["expires"]}

    def pair(self, code: str, label: str) -> dict:
        with self._lock:
            p = self._pair
            if not p or time.time() > p["expires"]:
                raise RobloxError("No active pairing code — click “Pair Roblox Studio” in AssetForge first.")
            if not secrets.compare_digest(code.strip(), p["code"]):
                p["attempts"] += 1
                if p["attempts"] >= PAIR_MAX_ATTEMPTS:
                    self._pair = None
                    raise RobloxError("Too many wrong codes — generate a new pairing code in AssetForge.")
                raise RobloxError("Wrong pairing code.")
            self._pair = None
        token = "afp_" + secrets.token_urlsafe(32)
        pid = uuid.uuid4().hex[:12]
        self.db.execute("INSERT INTO roblox_plugins(id, label, token_hash, created_at) VALUES (?,?,?,?)",
                        (pid, (label or "Roblox Studio")[:60], _hash(token), time.time()))
        self.publish({"type": "roblox", "event": "paired", "id": pid})
        return {"token": token, "plugin_id": pid, "scopes": ["library:read", "uploads:request"]}

    def verify(self, token: str | None) -> dict | None:
        if not token or not token.startswith("afp_"):
            return None
        row = self.db.one("SELECT * FROM roblox_plugins WHERE token_hash=? AND revoked=0", (_hash(token),))
        if row:
            self.db.execute("UPDATE roblox_plugins SET last_seen=? WHERE id=?", (time.time(), row["id"]))
        return row

    def plugins(self) -> list[dict]:
        return self.db.all("SELECT id, label, created_at, last_seen FROM roblox_plugins WHERE revoked=0 ORDER BY created_at DESC")

    def revoke(self, pid: str) -> None:
        self.db.execute("UPDATE roblox_plugins SET revoked=1 WHERE id=?", (pid,))

    # ---- uploads
    def _upload_out(self, row: dict) -> dict:
        return {k: row[k] for k in ("id", "asset_id", "version", "display_name", "status", "source", "requested_at", "decided_at",
                                    "roblox_asset_id", "moderation", "error")}

    def uploads(self, asset_id: str | None = None, status: str | None = None) -> list[dict]:
        sql, params = "SELECT * FROM roblox_uploads WHERE 1=1", []
        if asset_id:
            sql += " AND asset_id=?"; params.append(asset_id)
        if status:
            sql += " AND status=?"; params.append(status)
        return [self._upload_out(r) for r in self.db.all(sql + " ORDER BY requested_at DESC LIMIT 200", tuple(params))]

    def upload(self, uid: str) -> dict | None:
        row = self.db.one("SELECT * FROM roblox_uploads WHERE id=?", (uid,))
        return self._upload_out(row) if row else None

    def request_upload(self, asset_id: str, version: int, name: str, source: str) -> dict:
        existing = self.db.one("SELECT * FROM roblox_uploads WHERE asset_id=? AND version=? AND status IN ('awaiting_approval','uploading','processing')",
                               (asset_id, version))
        if existing:
            return self._upload_out(existing)
        uid = uuid.uuid4().hex[:12]
        self.db.execute("INSERT INTO roblox_uploads(id, asset_id, version, display_name, status, source, requested_at) VALUES (?,?,?,?,?,?,?)",
                        (uid, asset_id, version, name, "awaiting_approval", source, time.time()))
        self.publish({"type": "roblox", "event": "upload_requested", "id": uid, "asset_id": asset_id, "version": version, "source": source})
        return self.upload(uid)

    def reject(self, uid: str) -> dict:
        self.db.execute("UPDATE roblox_uploads SET status='rejected', decided_at=? WHERE id=? AND status='awaiting_approval'", (time.time(), uid))
        self.publish({"type": "roblox", "event": "upload", "id": uid})
        return self.upload(uid)

    def approve(self, uid: str, file: Path, description: str, wait: bool = False) -> dict:
        """User-approved upload. Runs in a background thread (or inline when wait=True, for tests)."""
        row = self.db.one("SELECT * FROM roblox_uploads WHERE id=?", (uid,))
        if not row or row["status"] != "awaiting_approval":
            raise RobloxError("This upload is not waiting for approval.")
        if not self.cloud_factory:
            raise RobloxError("Roblox Open Cloud is not configured.")
        cloud = self.cloud_factory()  # raises RobloxError when the key / creator is missing
        self._set(uid, status="uploading", decided_at=time.time())
        t = threading.Thread(target=self._do_upload, args=(uid, cloud, file, row["display_name"], description), daemon=True)
        t.start()
        if wait:
            t.join()
        return self.upload(uid)

    def _set(self, uid: str, **fields) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE roblox_uploads SET {cols} WHERE id=?", (*fields.values(), uid))
        self.publish({"type": "roblox", "event": "upload", "id": uid, **{k: v for k, v in fields.items() if k in ("status", "roblox_asset_id")}})

    def _do_upload(self, uid: str, cloud: OpenCloud, file: Path, name: str, description: str) -> None:
        try:
            op = cloud.create_model(file, name, description)
            self._set(uid, status="processing", operation_id=op)
            end = time.time() + self.poll_timeout
            while time.time() < end:
                res = cloud.operation(op)
                if res.get("done"):
                    if "error" in res:
                        raise RobloxError(f"Roblox processing failed: {json.dumps(res['error'])[:300]}")
                    resp = res.get("response") or {}
                    mod = (resp.get("moderationResult") or {}).get("moderationState")
                    self._set(uid, status="done", roblox_asset_id=str(resp.get("assetId")), moderation=mod)
                    return
                time.sleep(self.poll_interval)
            raise RobloxError("Timed out waiting for Roblox to process the asset.")
        except Exception as exc:  # noqa: BLE001 — reported to the user, never swallowed silently
            self._set(uid, status="failed", error=str(exc)[:500])

    def latest_roblox_ids(self, asset_id: str) -> dict[int, dict]:
        out: dict[int, dict] = {}
        for r in self.db.all("SELECT version, roblox_asset_id, moderation, status FROM roblox_uploads WHERE asset_id=? ORDER BY requested_at", (asset_id,)):
            out[r["version"]] = {"roblox_asset_id": r["roblox_asset_id"], "moderation": r["moderation"], "upload_status": r["status"]}
        return out
