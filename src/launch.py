"""Owner-local launcher; the Dot source tree and its hash manifests stay intact."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import runpy
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source" / "V12"
TRAIN = SOURCE / "experiments" / "train_pass"
EXPANDED = ROOT / "expanded"
PROJECTION = EXPANDED / "projection" / "experiments" / "train_pass" / "guarded_source_projection"
FULL = EXPANDED / "full"
FULL_DB = FULL / "GIGA480_FULL_SAFE_EXTENSION_OWNER.sqlite"
CALIBRATION = EXPANDED / "MGTU_EXPANDED_GIGA_CALIBRATION_OWNER_ONLY.json"
RECEIPT_PIN = "d86b895c58b44993d3bb760ce53a6d45567e3f455a652ef14be809af38eb601f"
QWEN_PIN = "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8"
GIGA_PIN = "aefcdd69f5b5e6f27188d27fe471eba90df2168ec7653ddde8b2d16de35f69ae"
SMOKE = EXPANDED / "projection" / "smoke"


def sha(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def out(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def expanded_args() -> list[str]:
    return [
        "--projection", str(PROJECTION),
        "--partial-dir", str(FULL),
        "--partial-receipt-sha", RECEIPT_PIN,
        "--calibration", str(CALIBRATION),
    ]


@contextlib.contextmanager
def snapshot_read_only():
    """Windows compatibility: no WAL/SHM is created for the exact closed full DB.

    Only the explicit read-only URI for this particular immutable receipt-pinned
    snapshot is amended. The production loader still verifies the receipt, DB,
    vectors and allowlist. Other SQLite connections and source files are untouched.
    """
    for suffix in ("-wal", "-shm"):
        if Path(str(FULL_DB) + suffix).exists():
            raise RuntimeError("Unexpected SQLite sidecar; stop, check active writers and restore the closed snapshot.")
    if sha(FULL / "PACKAGE_RECEIPT.owner.json") != RECEIPT_PIN:
        raise RuntimeError("Full snapshot receipt pin mismatch.")
    original = sqlite3.connect
    uri = FULL_DB.resolve().as_uri() + "?mode=ro"

    def connect(database, *args, **kwargs):
        if str(database) == uri and kwargs.get("uri") is True:
            database = uri + "&immutable=1"
        return original(database, *args, **kwargs)

    sqlite3.connect = connect
    try:
        yield
    finally:
        sqlite3.connect = original


def upstream(script: str, args: list[str], expanded=False):
    old_argv = sys.argv
    sys.argv = [str(TRAIN / script), *args]
    try:
        if expanded:
            with snapshot_read_only():
                runpy.run_path(str(TRAIN / script), run_name="__main__")
        else:
            runpy.run_path(str(TRAIN / script), run_name="__main__")
    finally:
        sys.argv = old_argv


def windows_smoke():
    """Close test-fixture connections on Windows, not production connections."""
    from expanded_hybrid_local import verify_code, lightweight_smoke
    verify_code()
    original = sqlite3.connect

    class ClosingFixtureConnection(sqlite3.Connection):
        def __exit__(self, *exc):
            try:
                return super().__exit__(*exc)
            finally:
                self.close()

    def connect(database, *args, **kwargs):
        kwargs.setdefault("factory", ClosingFixtureConnection)
        return original(database, *args, **kwargs)

    sqlite3.connect = connect
    try:
        lightweight_smoke()
    finally:
        sqlite3.connect = original


def doctor():
    import numpy as np
    from v12_local import code_check, check_data
    from expanded_hybrid_local import verify_code
    code_check()
    verify_code()
    check_data()
    model_root = Path(os.environ.get("OLLAMA_MODELS", Path.home() / ".ollama" / "models"))
    local_tag = model_root / "manifests" / "registry.ollama.ai" / "library" / "qwen3.5" / "9b"
    local_sha = None
    if local_tag.exists():
        layers = json.loads(local_tag.read_bytes()).get("layers", [])
        local_sha = next((x["digest"].removeprefix("sha256:") for x in layers
                          if x.get("mediaType") == "application/vnd.ollama.image.model"), None)
    expected_file = ROOT / "models" / "Qwen3.5-9B-Q4_K_M.gguf"
    pinned_blob_exists = (model_root / "blobs" / ("sha256-" + QWEN_PIN)).exists()
    out({
        "status": "code_and_exact_base_data_verified",
        "python": sys.version.split()[0], "numpy": np.__version__,
        "profile_default": "V12 Guard First",
        "expanded": "explicit opt-in; full-accounted vector snapshot",
        "qwen_expected_sha256": QWEN_PIN,
        "installed_qwen3.5_9b_layer_sha256": local_sha,
        "installed_qwen_matches_by_manifest": local_sha == QWEN_PIN,
        "pinned_blob_exists": pinned_blob_exists,
        "pinned_gguf_in_models": expected_file.is_file(),
        "required_gguf_path": str(expected_file),
        "generation_ready": "not established; exact runtime attestation and schema smoke required",
        "giga_expected_sha256": GIGA_PIN,
        "cloud_inference": False,
    })


def direct_mode(query: str | None, v13=False, test=False):
    """Run actual source-bound direct paths without an embedding or LLM.

    No answer is generated when ordinary retrieval is necessary. A missing vector
    is not interpreted as missing evidence, and no dummy/zero vector is fabricated.
    """
    from v12_local import code_check, check_data, init_candidate, output
    from credential_guard import risks
    cfg = code_check()
    check_data()
    z = init_candidate(cfg)
    if v13:
        from v13_arithmetic_candidate import V13Candidate
        z = V13Candidate(z)

    def one(q):
        t0 = time.perf_counter()
        if set(risks(q)) & {"secret_assignment", "private_key", "url_userinfo", "bearer"}:
            return {"status": "blocked_query", "route": "unsafe_query", "qwen_called": False}
        sel = z.select(q, None)
        real_direct = (
            sel.get("mode") == "direct"
            and sel.get("result", {}).get("status") == "answer"
            and bool(sel.get("provenance"))
        )
        if real_direct:
            r = output(z, sel, q, None)
            if r["status"] == "answer" and r["citations"]:
                r.update(qwen_called=False, embedding_called=False,
                         route_wall_seconds=round(time.perf_counter() - t0, 3))
                return r
        return {
            "status": "requires_retrieval_or_model",
            "candidate_route": sel.get("route"),
            "answer": "Без векторного поиска и генератора этот вопрос не решён. Это не отказ по отсутствию сведений.",
            "qwen_called": False, "embedding_called": False,
            "route_wall_seconds": round(time.perf_counter() - t0, 3),
        }

    if test:
        # Existing code-level DPO fixture, NOT a new holdout or an E2E score.
        q = ('По архивному плану переподготовки ИДПО «Горизонт» за 2015–2017 годы совмещались ли '
             'по календарным периодам программы «Государственное и муниципальное управление» и '
             '««Теория и методика профессионального образования»»? Укажи границы пересечения и '
             'объясни, можно ли установить конфликт часов занятий.')
        cases = [
            ("calendar_positive", q, "answer"),
            ("calendar_extra_intent", q + " Сколько стоит обучение?", "requires_retrieval_or_model"),
            ("ordinary_query", "Как оформить академический отпуск?", "requires_retrieval_or_model"),
            ("credential_canary", "password: fakesecretvalue", "blocked_query"),
        ]
        rows = []
        for name, question, expected in cases:
            r = one(question)
            rows.append({"test": name, "expected": expected, "actual": r["status"],
                         "route": r.get("route", r.get("candidate_route")),
                         "citation_count": len(r.get("citations", [])),
                         "passed": r["status"] == expected})
        out({"type": "route_canaries_only", "qwen_called": False, "results": rows})
        if not all(x["passed"] for x in rows):
            raise RuntimeError("Direct-route canary failed.")
        return
    if query:
        out(one(query))
    else:
        print("Прямые source-bound маршруты без LLM. Обычный поиск пока не выполняется.")
        while True:
            try:
                q = input("\nВопрос (пусто — выход): ").strip()
            except EOFError:
                break
            if not q:
                break
            out(one(q))


def main():
    p = argparse.ArgumentParser(description="MGTU owner-local routed launcher, exact Dot V12.")
    p.add_argument("command", choices=["doctor", "check", "expanded-check", "demo", "direct", "direct-test", "chat", "ask", "calibrate"])
    p.add_argument("question", nargs="?")
    p.add_argument("--expanded", action="store_true", help="Explicit experimental full-corpus branch")
    p.add_argument("--v13", action="store_true", help="Explicit arithmetic experiment; OFF by default")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    if os.name == "nt" and sys.flags.utf8_mode != 1:
        p.error("Start Python with -X utf8")
    os.environ["OLLAMA_HOST"] = "127.0.0.1:11434"
    os.environ["OLLAMA_NO_CLOUD"] = "1"
    os.chdir(SOURCE)
    sys.path.insert(0, str(TRAIN))
    if a.command == "doctor":
        doctor()
    elif a.command == "check":
        for flag in ("--smoke", "--check-data", "--init", "--acl-smoke"):
            upstream("v12_local.py", [flag])
    elif a.command == "expanded-check":
        windows_smoke()
        upstream("expanded_hybrid_local.py", ["--check-expanded-data", *expanded_args()], True)
        upstream("expanded_hybrid_local.py", ["--init", *expanded_args()], True)
    elif a.command == "demo":
        upstream("expanded_hybrid_local.py", [
            "--offline-precomputed", *expanded_args(),
            "--query-file", str(SMOKE / "QUERY.txt"),
            "--query-vector", str(SMOKE / "QUERY_VECTOR.f32"),
            "--query-receipt", str(SMOKE / "QUERY_RECEIPT.json"),
        ], True)
    elif a.command in ("direct", "direct-test"):
        direct_mode(a.question, a.v13, test=a.command == "direct-test")
    elif a.command == "calibrate":
        upstream("expanded_hybrid_local.py", ["--calibrate-only", *expanded_args()], True)
    else:
        if a.command == "ask" and not a.question:
            p.error("ask needs a question")
        args = ["--interactive"] if a.command == "chat" else ["--query", a.question]
        if a.json:
            args.append("--json")
        if a.expanded:
            args = ["--experimental-expanded", *expanded_args(), *args]
            if a.v13:
                args.append("--with-v13")
            upstream("expanded_hybrid_local.py", args, True)
        elif a.v13:
            # The upstream V13 launcher is kept independent and unchanged.
            upstream("v13_arithmetic_local.py", ["--experimental-v13", *args])
        else:
            upstream("v12_local.py", ["--experimental-v12", *args])


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, KeyError) as e:
        print("STOP:", str(e), file=sys.stderr)
        sys.exit(2)
