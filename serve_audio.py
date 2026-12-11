import json
import os
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

class RangeAudioHandler(SimpleHTTPRequestHandler):
    def guess_type(self, path):
        low = path.lower()
        if low.endswith(".mp3"):
            return "audio/mpeg"
        if low.endswith(".mp4"):
            return "video/mp4"
        if low.endswith(".webm"):
            return "video/webm"
        if low.endswith(".mov"):
            return "video/quicktime"
        if low.endswith(".gif"):
            return "image/gif"
        if low.endswith(".webp"):
            return "image/webp"
        return super().guess_type(path)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/upload_media":
            self.send_error(404, "Not found")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                raise ValueError("Empty body")
            qs = parse_qs(parsed.query)
            raw_name = os.path.basename(qs.get("name", ["media.bin"])[0]) or "media.bin"
            safe_name = f"{int(time.time() * 1000)}_{raw_name}"
            out_path = os.path.join(UPLOAD_DIR, safe_name)

            remaining = length
            with open(out_path, "wb") as out:
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    out.write(chunk)
                    remaining -= len(chunk)

            payload = json.dumps({"ok": True, "url": f"./uploads/{safe_name}"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except Exception as e:
            err_payload = json.dumps({"ok": False, "error": str(e)}).encode("utf-8")
            self.send_response(400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(err_payload)))
            self.end_headers()
            self.wfile.write(err_payload)

    def send_head(self):
        path = self.translate_path(self.path.split("?", 1)[0])
        if os.path.isdir(path):
            return super().send_head()
        ctype = self.guess_type(path)
        if not os.path.exists(path):
            self.send_error(404, "File not found")
            return None
        f = open(path, "rb")
        size = os.fstat(f.fileno()).st_size
        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes="):
            try:
                start_s, end_s = range_header[6:].split("-", 1)
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else size - 1
                if start >= size:
                    self.send_error(416, "Requested Range Not Satisfiable")
                    f.close()
                    return None
                end = min(end, size - 1)
                length = end - start + 1
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                f.seek(start)
                return f
            except Exception:
                pass
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        return f

    def copyfile(self, source, outputfile):
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            try:
                _, end_s = rng[6:].split("-", 1)
                cur = source.tell()
                size = os.fstat(source.fileno()).st_size
                end = min(int(end_s) if end_s else size - 1, size - 1)
                remaining = end - cur + 1
                while remaining > 0:
                    chunk = source.read(min(65536, remaining))
                    if not chunk:
                        break
                    outputfile.write(chunk)
                    remaining -= len(chunk)
                return
            except Exception:
                pass
        super().copyfile(source, outputfile)

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), RangeAudioHandler).serve_forever()
