#!/usr/bin/env python3
"""Демонстрациялық деректерді REST API арқылы жүктеу (қайта іске қосуға болады — қайталанбайды).

Тек Python стандартты кітапханасы қолданылады. Әр жұмыс жүктелмес бұрын
`GET /api/v1/works?q=<тақырып>` арқылы бар-жоғы тексеріледі (студент + тақырып бойынша).

Қолдану:
  python3 scripts/seed_demo.py                       # .env ішіндегі WEB_PORT және API_TOKEN
  python3 scripts/seed_demo.py --url http://localhost:8085 --api-key <кілт>
"""
import argparse
import json
import mimetypes
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo_data"


def read_env() -> dict:
    env = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip()
    return env


def multipart(fields: dict, file_field: str, file_path: Path) -> tuple[bytes, str]:
    boundary = f"----coursecheck{uuid.uuid4().hex}"
    lines = []
    for name, value in fields.items():
        lines += [f"--{boundary}", f'Content-Disposition: form-data; name="{name}"', "", value]
    body = "\r\n".join(lines).encode("utf-8") + b"\r\n"
    ctype = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    body += (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; "
        f"filename=\"{file_path.name}\"\r\nContent-Type: {ctype}\r\n\r\n"
    ).encode("utf-8")
    body += file_path.read_bytes() + f"\r\n--{boundary}--\r\n".encode("utf-8")
    return body, f"multipart/form-data; boundary={boundary}"


def request(url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def exists(base: str, item: dict) -> bool:
    query = urllib.parse.urlencode({"q": item["topic"], "per_page": 100})
    found = request(f"{base}/api/v1/works?{query}")
    return any(w["student_name"] == item["student_name"] and w["topic"] == item["topic"] for w in found["items"])


def main() -> int:
    env = read_env()
    parser = argparse.ArgumentParser(description="CourseCheck демо-деректерін жүктеу")
    parser.add_argument("--url", default=f"http://localhost:{env.get('WEB_PORT', '8085')}")
    parser.add_argument("--api-key", default=env.get("API_TOKEN", ""))
    args = parser.parse_args()
    base = args.url.rstrip("/")
    if not args.api_key:
        print("✖ API кілті жоқ: .env ішінде API_TOKEN көрсетіңіз немесе --api-key беріңіз", file=sys.stderr)
        return 1

    manifest = json.loads((DEMO / "manifest.json").read_text(encoding="utf-8"))
    created = skipped = 0
    for item in manifest:
        label = f"{item['key']}. {item['student_name']} — {item['topic']}"
        if exists(base, item):
            print(f"↷ бар, өткізілді: {label}")
            skipped += 1
            continue
        fields = {k: item[k] for k in ("student_name", "group_name", "topic", "discipline")}
        body, ctype = multipart(fields, "file", DEMO / item["file"])
        try:
            work = request(f"{base}/api/v1/works", "POST", body, {"Content-Type": ctype, "X-API-Key": args.api_key})
        except urllib.error.HTTPError as exc:
            print(f"✖ {label}: HTTP {exc.code} {exc.read().decode('utf-8', 'replace')}", file=sys.stderr)
            return 1
        pct = "—" if work["originality"] is None else f"{work['originality']:.1f}%"
        print(f"✔ #{work['id']:<3} {label}")
        print(f"      мәртебе: {work['status_label']} | түпнұсқалық: {pct} | күтілген: {item['expected']}")
        created += 1
    print(f"\nҚорытынды: жаңадан қосылды={created}, бұрыннан бар={skipped}, барлығы={len(manifest)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
