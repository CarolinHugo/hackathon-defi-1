from fastapi.testclient import TestClient
from app.main import create_app
from test_generation import project_with_sketch
from test_source_geometry import spec


def test_four_views_require_geometry_and_complete_matching_batch(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as c:
        p = project_with_sketch(c)
        url = f"/api/projects/{p['id']}"
        assert (
            c.post(
                url + "/jobs", json={"revision": p["revision"], "kind": "views"}
            ).status_code
            == 422
        )
        p = c.post(
            url + "/geometry",
            json={
                "revision": p["revision"],
                "spec": spec(p["clean_validation"]["asset"]["id"]).model_dump(),
            },
        ).json()
        p = c.post(
            url + "/geometry/validate",
            json={"revision": p["revision"], "geometry_id": p["geometry"]["id"]},
        ).json()
        j = c.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "views"}
        ).json()
        assert j["geometry"]["fingerprint"] == p["geometry"]["fingerprint"]
        app.state.store.update_job(
            j["id"],
            status="succeeded",
            output=p["sketch"],
            views=[{"key": "front", "asset": p["sketch"]}],
        )
        assert (
            c.post(
                url + "/validate", json={"revision": p["revision"], "job_id": j["id"]}
            ).status_code
            == 422
        )
        app.state.store.update_job(
            j["id"],
            views=[
                {"key": k, "asset": p["sketch"]}
                for k in ["front", "side", "top", "perspective"]
            ],
        )
        p = c.post(
            url + "/validate", json={"revision": p["revision"], "job_id": j["id"]}
        ).json()
        assert p["validated_variant_id"] == j["id"]
        changed = {
            **p["geometry"]["spec"],
            "dimensions": {**p["geometry"]["spec"]["dimensions"], "width": 600},
        }
        p = c.patch(
            url, json={"revision": p["revision"], "geometry_draft": changed}
        ).json()
        assert p["geometry"]["dirty"] and not p["validated_variant_id"]
        assert (
            c.post(
                url + "/validate", json={"revision": p["revision"], "job_id": j["id"]}
            ).status_code
            == 422
        )
