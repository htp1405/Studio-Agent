import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://localhost:8000/api/v1"


def post(path, body):
    req = Request(BASE + path, data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"})
    try:
        with urlopen(req) as res:
            return json.load(res)
    except HTTPError as e:
        raise SystemExit(f"LOI {e.code} {path}: {e.read().decode()}")


project = post("/projects", {"name": "Video cafe"})
agent = post(f"/agents/projects/{project['id']}", {
    "name": "Script Writer",
    "role": "writer",
    "system_prompt": "Bạn viết kịch bản video bằng tiếng Việt, tối đa 3 câu.",
})
result = post(f"/agents/{agent['id']}/run",
              {"input": "Giới thiệu một quán cà phê ở Sài Gòn"})
print(result["output"])