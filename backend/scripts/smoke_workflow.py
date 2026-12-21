import json
from urllib.request import Request, urlopen

BASE = "http://localhost:8000/api/v1"


def post(path, body):
    req = Request(BASE + path, data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"})
    with urlopen(req) as res:
        return json.load(res)


pid = post("/projects", {"name": "Video cafe"})["id"]

writer = post(f"/agents/projects/{pid}", {
    "name": "Writer", "role": "writer",
    "system_prompt": "Viết kịch bản video tiếng Việt, tối đa 5 câu.",
})
reviewer = post(f"/agents/projects/{pid}", {
    "name": "Reviewer", "role": "reviewer",
    "system_prompt": "Sửa kịch bản cho hấp dẫn hơn. Chỉ trả về bản đã sửa.",
})

wf = post(f"/workflows/projects/{pid}", {
    "name": "Write and review",
    "graph_config": {"steps": [writer["id"], reviewer["id"]]},
})

run = post(f"/workflows/{wf['id']}/run",
           {"input": "Giới thiệu một quán cà phê ở Sài Gòn"})

for step in run["steps"]:
    print(f"\n--- {step['agent']} ---\n{step['output']}")