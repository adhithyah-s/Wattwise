"""Stage the Vercel project from source, synthetic data and the built React frontend."""
import gzip
import lightgbm as lgb
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import demo_sessions, forecasting
from backend.app.auth import ADMIN_ROLE, VIEWER_ROLE, hash_password
from backend.app.storage import SCHEMA
from backend.app.portable_model import Forest

DEST = ROOT / ".vercel-deploy" / "wattwise-campus-console"


def stage_demo_accounts(dest):
    """Stage only the two public fictional roles, never a developer's account file."""
    accounts = [
        {"campus_id": "BMSIT-DEMO-ADMIN-01", "name": "Ananya Rao", "role": ADMIN_ROLE,
         "password_hash": hash_password("WattWise-Demo-2026"), "fictional": True},
        {"campus_id": "BMSIT-DEMO-VIEWER-01", "name": "Kiran Shetty", "role": VIEWER_ROLE,
         "password_hash": hash_password("WattWise-Viewer-2026"), "fictional": True},
    ]
    folder = dest / "config"
    folder.mkdir(exist_ok=True)
    (folder / "admins.json").write_text(json.dumps({"admins": accounts}), encoding="utf-8")


def export_tree(node):
    if "leaf_value" in node:
        return node["leaf_value"]
    if node["decision_type"] != "<=" or node["missing_type"] == "Zero":
        raise ValueError("Unsupported tree split")
    return [node["split_feature"], node["threshold"], node["default_left"],
            export_tree(node["left_child"]), export_tree(node["right_child"])]


def main():
    app_dir = DEST / "backend" / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    for source in (ROOT / "backend/app").glob("*.py"):
        shutil.copy2(source, app_dir / source.name)
    shutil.copytree(ROOT / "scenarios", DEST / "scenarios", dirs_exist_ok=True)
    stage_demo_accounts(DEST)
    shutil.copytree(ROOT / "frontend/dist", DEST / "public", dirs_exist_ok=True)
    models, metrics = forecasting.train()
    trees = {key: [export_tree(tree["tree_structure"]) for tree in model.dump_model()["tree_info"]]
             for key, model in models.items()}
    # Also ship the exact boosters (main and 10%/90% quantile) as LightGBM model text. When LightGBM is installed on
    # the host they are loaded instead of the portable trees, so TreeSHAP contributions and intervals work without
    # training at cold start. Without LightGBM the portable trees are used as before.
    quantiles = forecasting.quantile_models() or {}
    (app_dir / "trained.json").write_text(json.dumps({
        "models": trees, "evaluation": metrics,
        "boosters": {key: model.model_to_string() for key, model in models.items()},
        "quantiles": {key: [q.model_to_string() for q in pair] for key, pair in quantiles.items()},
    }), encoding="utf-8")
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        demo_sessions.seed(db)
        db.execute("PRAGMA user_version=1")
        db.commit()
        (app_dir / "seed.sqlite3.gz").write_bytes(gzip.compress(db.serialize()))
        # Compare the hosted and native predictors on the full evaluation week.
        for key, room in forecasting.ROOMS.items():
            rows = []
            for i in range(7 * 96):
                target = forecasting.MIDNIGHT - i * forecasting.STEP
                lag = forecasting.historical_kw(room, target - forecasting.WEEK)
                rows.append(forecasting.features(room, target, lag))
            native = models[key].predict(rows, num_threads=1)
            portable = Forest(trees[key]).predict(rows)
            shipped = lgb.Booster(model_str=models[key].model_to_string()).predict(rows, num_threads=1)
            if any(abs(a - b) > 1e-9 for a, b in zip(native, shipped, strict=True)):
                raise ValueError("Shipped booster mismatch for " + key)
            if any(abs(a - b) > 1e-9 for a, b in zip(native, portable, strict=True)):
                raise ValueError("Model export mismatch for " + key)
    finally:
        db.close()
    (DEST / "api").mkdir(exist_ok=True)
    (DEST / "api/index.py").write_text(
        'import ctypes\nimport os\nfrom pathlib import Path\n'
        'ctypes.CDLL(str(Path(__file__).resolve().parents[1] / "backend/libgomp.so.1"))\n'
        'os.environ["WATTWISE_HOSTED"] = "1"\nfrom backend.app.main import app\n', encoding="utf-8")
    (DEST / ".python-version").write_text("3.13\n", encoding="utf-8")
    shutil.copy2(ROOT / "requirements.txt", DEST / "requirements.txt")
    config = {
        "framework": None, "outputDirectory": "public", "regions": ["iad1"],
        "buildCommand": "cp /usr/lib64/libgomp.so.1 backend/libgomp.so.1",
        "functions": {"api/index.py": {"includeFiles": "{backend/**,scenarios/**,config/**}", "maxDuration": 60}},
        "rewrites": [{"source": "/api/:path*", "destination": "/api/index"}],
        "headers": [{"source": "/((?!assets/).*)", "headers": [{"key": "Cache-Control", "value": "no-store"}]}],
    }
    (DEST / "vercel.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    (DEST / ".vercelignore").write_text(".env*\n__pycache__/\n*.pyc\n", encoding="utf-8")
    print(f"Staged {DEST.name}. All {len(models) * 7 * 96:,} exported model predictions matched.")


if __name__ == "__main__":
    main()
