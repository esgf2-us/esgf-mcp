import ast
import hashlib
import http.server
import json
import runpy
import subprocess
import sys
import threading
from functools import partial

import pytest

from esgf_mcp.config import Settings
from esgf_mcp.core import catalog, plan, scripts
from esgf_mcp.server import create_server

COLL_A = "aaaaaaaa-1111-2222-3333-444444444444"
COLL_B = "bbbbbbbb-1111-2222-3333-444444444444"


def info(path, **kw):
    base = {
        "key": "CMIP6.X.tas",
        "path": path,
        "size": 4,
        "checksum_type": "SHA256",
        "checksum": hashlib.sha256(b"data").hexdigest(),
        "HTTPServer": [],
        "OPENDAP": [],
        "Globus": [],
    }
    return base | kw


def make_plan(infos, facets=None):
    return plan.build_plan("CMIP6", facets or {"variable_id": "tas"}, infos)


def test_build_plan_totals_and_warnings():
    p = make_plan(
        [
            info("a/f1.nc", Globus=[f"globus:{COLL_A}/css/a/f1.nc"]),
            info("a/f2.nc"),
            info("../evil.nc", HTTPServer=["http://x/evil.nc"]),
            info("/abs.nc", HTTPServer=["http://x/abs.nc"]),
        ]
    )
    assert p.total_files == 2
    assert p.total_bytes == 8
    assert p.files[0].globus[0].collection == COLL_A
    assert p.files[0].globus[0].path == "css/a/f1.nc"
    assert sum("unsafe path" in w for w in p.warnings) == 2
    assert any("no HTTPS or Globus source for a/f2.nc" in w for w in p.warnings)


def test_https_script_downloads_and_verifies(tmp_path):
    served = tmp_path / "served"
    served.mkdir()
    (served / "f1.nc").write_bytes(b"data")
    (served / "f2.nc").write_bytes(b"corrupt")  # checksum will not match
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(served))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        p = make_plan(
            [
                info("d/f1.nc", HTTPServer=[f"{base}/f1.nc"]),
                info("d/f2.nc", HTTPServer=[f"{base}/f2.nc"]),
            ]
        )
        script = tmp_path / "dl.py"
        script.write_text(scripts.https_script(p, "unused"))
        dest = tmp_path / "out"
        run = subprocess.run(
            [sys.executable, "-I", str(script), str(dest)],
            capture_output=True, text=True, timeout=60,
        )
    finally:
        httpd.shutdown()
    assert (dest / "d/f1.nc").read_bytes() == b"data"
    assert not (dest / "d/f2.nc").exists()  # bad checksum removed
    assert run.returncode == 1
    assert "1/2 files ok" in run.stdout
    assert "FAILED: d/f2.nc" in run.stderr


def test_https_script_skips_verified_existing_file(tmp_path):
    p = make_plan([info("d/f1.nc", HTTPServer=["http://127.0.0.1:1/unreachable"])])
    dest = tmp_path / "out"
    (dest / "d").mkdir(parents=True)
    (dest / "d/f1.nc").write_bytes(b"data")
    script = tmp_path / "dl.py"
    script.write_text(scripts.https_script(p, "unused"))
    run = subprocess.run(
        [sys.executable, "-I", str(script), str(dest)], capture_output=True, text=True
    )
    assert run.returncode == 0 and "1/1 files ok" in run.stdout


def test_globus_script_groups_by_collection_and_quotes(tmp_path):
    p = make_plan(
        [
            info("d/f1.nc", Globus=[f"globus:{COLL_A}/css/f1.nc", f"globus:{COLL_B}/x/f1.nc"]),
            info("d/f 2.nc", Globus=[f"globus:{COLL_A}/css/f 2.nc"]),
            info("d/f3.nc", HTTPServer=["http://x/f3.nc"]),
        ]
    )
    script, skipped = scripts.globus_cli_script(p, "dest-uuid", "/~/data")
    assert [f.path for f in skipped] == ["d/f3.nc"]
    assert script.count("globus transfer") == 1  # COLL_A holds the most files
    assert f"globus transfer {COLL_A}" in script
    assert "'/css/f 2.nc' '/~/data/d/f 2.nc'" in script
    f = tmp_path / "t.sh"
    f.write_text(script)
    assert subprocess.run(["bash", "-n", str(f)]).returncode == 0


def test_intake_script_is_valid_python():
    p = make_plan([info("d/f1.nc")])
    src = scripts.intake_script(p, "CMIP6", {"variable_id": ["tas", "pr"]}, "data", "ep-uuid")
    ast.parse(src)
    assert "globus_endpoint='ep-uuid'" in src and "globus_path='data'" in src
    src = scripts.intake_script(p, "CMIP6", {"variable_id": "tas"}, "", None)
    ast.parse(src)
    assert "to_path_dict()" in src


def test_globus_requires_endpoint():
    with pytest.raises(ValueError, match="globus_endpoint"):
        scripts.generate("globus_cli", make_plan([info("a.nc")]), "CMIP6", {}, None, None)


def test_script_size_limit(monkeypatch):
    monkeypatch.setattr(scripts, "MAX_EMBEDDED_FILES", 1)
    p = make_plan([info("a.nc", HTTPServer=["http://x/a"]), info("b.nc", HTTPServer=["http://x/b"])])
    with pytest.raises(ValueError, match="too many"):
        scripts.https_script(p, "d")


async def test_tools_end_to_end(monkeypatch):
    monkeypatch.setattr(
        catalog,
        "file_infos",
        lambda project, facets, allow=(): [info("d/f1.nc", HTTPServer=["http://x/f1.nc"])],
    )
    server = create_server(Settings())
    assert {"plan_download", "generate_script"} <= {t.name for t in await server.list_tools()}
    res = await server.call_tool("plan_download", {"facets": {"variable_id": "tas"}})
    data = res.structured_content
    assert data["total_files"] == 1 and data["files"][0]["https"] == ["http://x/f1.nc"]
    res = await server.call_tool(
        "generate_script", {"kind": "https", "facets": {"variable_id": "tas"}}
    )
    ast.parse(res.structured_content["script"])
    assert json.dumps(res.structured_content["notes"])


def test_multihash_checksum_and_url_ordering():
    digest = hashlib.sha256(b"data").hexdigest()
    p = make_plan(
        [
            info(
                "a.nc",
                checksum_type=None,
                checksum="1220" + digest,
                HTTPServer=["http://m/a", "https://n/a", "https://n/a"],
            ),
            info("b.nc", checksum_type=None, checksum="d50510deadbeef", HTTPServer=["https://n/b"]),
        ]
    )
    assert (p.files[0].checksum_type, p.files[0].checksum) == ("SHA256", digest)
    assert p.files[0].https == ["https://n/a", "http://m/a"]
    assert any("unrecognized checksum format" in w and "b.nc" in w for w in p.warnings)


@pytest.mark.network
def test_live_plan_matches_real_files():
    facets = {"variable_id": "tas", "experiment_id": "historical", "source_id": "CESM2",
              "frequency": "mon", "member_id": "r1i1p1f1"}
    p = plan.build_plan("CMIP6", facets, catalog.file_infos("CMIP6", facets))
    assert p.total_files >= 1 and p.total_bytes > 0
    assert all(f.https or f.globus for f in p.files)
    assert all(f.checksum_type == "SHA256" for f in p.files)


def test_https_script_resumes_truncated_download(tmp_path):
    payload = bytes(range(256)) * 40
    seen = []

    class Flaky(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            rng = self.headers.get("Range")
            seen.append(rng)
            if rng:
                start = int(rng.split("=")[1].rstrip("-"))
                body, status = payload[start:], 206
            else:
                body, status = payload, 200
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if len(seen) == 1:  # first response: promise everything, send half, hang up
                self.wfile.write(body[: len(body) // 2])
                self.close_connection = True
            else:
                self.wfile.write(body)

        def log_message(self, *a):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Flaky)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        info_ = info(
            "d/f.nc",
            size=len(payload),
            checksum=hashlib.sha256(payload).hexdigest(),
            HTTPServer=[f"http://127.0.0.1:{httpd.server_port}/f.nc"],
        )
        script = tmp_path / "dl.py"
        script.write_text(scripts.https_script(make_plan([info_]), "unused"))
        dest = tmp_path / "out"
        run = subprocess.run(
            [sys.executable, "-I", str(script), str(dest)],
            capture_output=True, text=True, timeout=60,
        )
    finally:
        httpd.shutdown()
    assert run.returncode == 0, run.stderr
    assert (dest / "d/f.nc").read_bytes() == payload
    assert "short read" in run.stderr and "attempt 1/3" in run.stderr
    assert seen[0] is None and seen[1] == f"bytes={len(payload) // 2}-"
    assert not list(dest.rglob("*.part"))


def test_intake_script_sets_cache_for_gcp_destination():
    p = make_plan([info("d/f1.nc")])
    src = scripts.intake_script(p, "CMIP6", {"variable_id": "tas"}, "/~/esgf-data", "ep")
    ast.parse(src)
    assert "intake_esgf.conf.set(local_cache=['~/esgf-data'])" in src
    assert "globus_path='/~/esgf-data'" in src


def test_hidden_destination_is_flagged():
    p = make_plan([info("d/f1.nc", Globus=[f"globus:{COLL_A}/css/f1.nc"])])
    for kind in ("globus_cli", "intake_esgf"):
        out = scripts.generate(kind, p, "CMIP6", {}, "/~/.esgf", "ep")
        assert any("hidden directory" in n for n in out["notes"])
    out = scripts.generate("globus_cli", p, "CMIP6", {}, "/~/esgf-data", "ep")
    assert not any("hidden" in n for n in out["notes"])


def test_globus_script_checks_destination_first(tmp_path):
    p = make_plan([info("d/f1.nc", Globus=[f"globus:{COLL_A}/css/f1.nc"])])
    script, _ = scripts.globus_cli_script(p, "dest-uuid", "/~/data")
    assert script.index("globus mkdir") < script.index("globus transfer")
    f = tmp_path / "t.sh"
    f.write_text(script)
    assert subprocess.run(["bash", "-n", str(f)]).returncode == 0


def test_stream_script_lists_every_opendap_link(tmp_path):
    p = make_plan([
        info("d/f1.nc", OPENDAP=["http://x/dodsC/f1.nc"]),
        info("d/f2.nc", OPENDAP=["http://x/dodsC/f2.nc"]),
        info("d/f3.nc"),
    ])
    out = scripts.generate("stream", p, "CMIP6", {"variable_id": "tas"}, "/x", "ep")
    f = tmp_path / "esgf_stream.py"
    f.write_text(out["script"])
    ast.parse(out["script"])
    ns = runpy.run_path(str(f))
    assert sum(map(len, ns["LINKS"].values())) == 2
    assert out["filename"] == "esgf_stream.py"
    assert any("ignored" in n for n in out["notes"])
    assert any("1 of 3" in n for n in out["notes"])


def test_allow_collections_keeps_blacklisted_endpoint(monkeypatch):
    from intake_esgf import base

    uuid = "dea29ae8-bb92-4c63-bdbc-260522c92fe8"
    rec = {"key": "k", "path": "d/f.nc", "size": 1, "Globus": [f"globus:{uuid}/p/f.nc"]}

    class Cat:
        def search(self, **kw):
            return self

        def _get_file_info(self, quiet=True):
            return [dict(rec)]

    monkeypatch.setattr("intake_esgf.ESGFCatalog", Cat)
    assert catalog.file_infos("CMIP6", {})[0]["Globus"] == []
    kept = catalog.file_infos("CMIP6", {}, (uuid,))[0]["Globus"]
    assert kept == [f"globus:{uuid}/p/f.nc"]
    assert uuid not in base.get_globus_endpoints(dict(rec))


def test_checksum_hex_preferred_over_multihash():
    digest = "ab" * 32
    p = make_plan([info("d/a.nc", checksum_type="sha256", checksum="1220" + digest,
                        checksum_hex=digest)])
    assert (p.files[0].checksum_type, p.files[0].checksum) == ("SHA256", digest)


@pytest.fixture
def served(monkeypatch):
    rec = info(
        "d/f1.nc",
        HTTPServer=["https://x/f1.nc"],
        OPENDAP=["https://x/dodsC/f1.nc"],
        Globus=["globus:11111111-2222-3333-4444-555555555555/p/f1.nc"],
    )
    monkeypatch.setattr(catalog, "file_infos", lambda project, facets, allow=(): [rec])
    return create_server(Settings())


@pytest.mark.parametrize(
    "kind,args,filename,marker",
    [
        ("https", {}, "esgf_download.py", "FILES = json.loads"),
        ("stream", {}, "esgf_stream.py", "LINKS = json.loads"),
        ("intake_esgf", {}, "esgf_intake.py", "to_path_dict()"),
        ("intake_esgf", {"globus_endpoint": "ep", "destination": "/~/d"},
         "esgf_intake.py", "globus_endpoint='ep'"),
        ("globus_cli", {"globus_endpoint": "ep", "destination": "/~/d"},
         "esgf_transfer.sh", "globus transfer"),
    ],
)
async def test_generate_script_every_kind_through_server(served, tmp_path, kind, args, filename, marker):
    res = await served.call_tool(
        "generate_script", {"kind": kind, "facets": {"variable_id": "tas"}, **args}
    )
    out = res.structured_content
    assert out["kind"] == kind and out["filename"] == filename and marker in out["script"]
    f = tmp_path / filename
    f.write_text(out["script"])
    if filename.endswith(".py"):
        ast.parse(out["script"])
    else:
        assert subprocess.run(["bash", "-n", str(f)]).returncode == 0


@pytest.mark.parametrize(
    "args,text",
    [
        ({"kind": "globus_cli"}, "globus_endpoint"),
        ({"kind": "bogus"}, "kind"),
    ],
)
async def test_generate_script_errors_reach_the_client(served, args, text):
    with pytest.raises(Exception, match=text):
        await served.call_tool("generate_script", {"facets": {"variable_id": "tas"}, **args})
