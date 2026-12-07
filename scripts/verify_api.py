"""Step 3 自测：用 FastAPI TestClient 打真实库，跑 environment CRUD 全流程。

运行： python scripts/verify_api.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

BASE = "/api/v1/environments"
NAME = "自测环境-verify-api"


def main() -> int:
    client = TestClient(app)
    errors: list[str] = []

    # 前置清理：删掉上次可能残留的同名数据
    pre = client.get(BASE, params={"env_name": NAME}).json()["data"]
    for item in pre:
        if item["env_name"] == NAME:
            client.delete(f"{BASE}/{item['id']}")
    print(f"[0] 前置清理完成，残留 {len(pre)} 条")

    # 1) 新增
    r = client.post(BASE, json={
        "env_name": NAME,
        "base_url": "https://t.example.com",
        "headers": {"token": "abc", "X-Tenant": "T1"},
        "remark": "接口自测",
        "create_user": "tester",
    })
    body = r.json()
    print(f"[1] 新增 -> http={r.status_code} body={body}")
    if body.get("code") != 200 or not body.get("data", {}).get("id"):
        errors.append("新增失败")
        print("[FAIL] 新增未成功，终止")
        return 1
    env_id = body["data"]["id"]
    if body["data"].get("headers") != {"token": "abc", "X-Tenant": "T1"}:
        errors.append("新增返回的 headers 不正确")
    if not body["data"].get("create_time"):
        errors.append("新增返回缺少 create_time（server_default 未生效）")

    # 2) 列表：不应包含 headers
    r = client.get(BASE, params={"env_name": NAME})
    items = r.json()["data"]
    print(f"[2] 列表 -> {items}")
    if not items:
        errors.append("列表为空")
    elif "headers" in items[0]:
        errors.append("列表接口不应返回 headers")

    # 3) 详情：应包含 headers
    r = client.get(f"{BASE}/{env_id}")
    detail = r.json()["data"]
    print(f"[3] 详情 -> {detail}")
    if detail.get("headers") != {"token": "abc", "X-Tenant": "T1"}:
        errors.append("详情接口应返回 headers")

    # 4) 更新
    r = client.put(f"{BASE}/{env_id}", json={"base_url": "https://t2.example.com", "remark": "更新后"})
    upd = r.json()["data"]
    print(f"[4] 更新 -> base_url={upd.get('base_url')} remark={upd.get('remark')}")
    if upd.get("base_url") != "https://t2.example.com":
        errors.append("更新 base_url 失败")
    if upd.get("headers") != {"token": "abc", "X-Tenant": "T1"}:
        errors.append("更新不应清空未传的 headers")

    # 5) 重名 -> code 400
    r = client.post(BASE, json={"env_name": NAME, "base_url": "https://dup.example.com"})
    print(f"[5] 重名 -> http={r.status_code} code={r.json().get('code')}")
    if r.json().get("code") != 400:
        errors.append("重名未返回 code=400")

    # 6) 不存在 -> 404（统一格式）
    r = client.get(f"{BASE}/99999999")
    print(f"[6] 不存在 -> http={r.status_code} body={r.json()}")
    if r.status_code != 404 or r.json().get("code") != 404:
        errors.append("不存在未返回统一 404")

    # 7) 参数校验 -> 422（统一格式）
    r = client.post(BASE, json={"base_url": "https://x.example.com"})  # 缺 env_name
    print(f"[7] 参数校验 -> http={r.status_code} code={r.json().get('code')}")
    if r.status_code != 422 or r.json().get("code") != 422:
        errors.append("参数校验未返回统一 422")

    # 8) 删除
    r = client.delete(f"{BASE}/{env_id}")
    print(f"[8] 删除 -> code={r.json().get('code')} msg={r.json().get('msg')}")
    if r.json().get("code") != 200:
        errors.append("删除失败")
    r = client.get(f"{BASE}/{env_id}")
    if r.status_code != 404:
        errors.append("删除后仍能查到")

    print()
    if errors:
        print(f"[FAIL] 接口自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] environment CRUD 真实库自测通过（新增/列表脱敏/详情/更新/重名/404/422/删除）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
