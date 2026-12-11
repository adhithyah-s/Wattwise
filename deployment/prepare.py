"""Stage the Vercel project from source, synthetic data and the built React frontend."""
import gzip
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import forecasting
from backend.app.main import reset
from backend.app.storage import SCHEMA
from backend.app.portable_model import Forest

DEST = ROOT / ".vercel-deploy" / "wattwise-campus-console"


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
    # Admin accounts are not bundled: set WATTWISE_ADMINS_FILE on the host to a file created with
    # `python -m backend.app.auth`.
    shutil.copytree(ROOT / "frontend/dist", DEST / "public", dirs_exist_ok=True)
    models, metrics = forecasting.train()
    trees = {key: [export_tree(tree["tree_structure"]) for tree in model.dump_model()["tree_info"]]
             for key, model in models.items()}
    (app_dir / "trained.json").write_text(json.dumps({"models": trees, "evaluation": metrics}), encoding="utf-8")
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        reset(db)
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
            if any(abs(a - b) > 1e-9 for a, b in zip(native, portable, strict=True)):
                raise ValueError("Model export mismatch for " + key)
    finally:
        db.close()
    (DEST / "api").mkdir(exist_ok=True)
    (DEST / "api/index.py").write_text('import os\nos.environ["WATTWISE_HOSTED"] = "1"\nfrom backend.app.main import app\n', encoding="utf-8")
    (DEST / ".python-version").write_text("3.13\n", encoding="utf-8")
    (DEST / "requirements.txt").write_text("fastapi==0.162.0\nhttpx==0.28.1\nuvicorn==0.54.0\n", encoding="utf-8")
    config = {
        "framework": None, "outputDirectory": "public", "regions": ["iad1"],
        "functions": {"api/index.py": {"includeFiles": "{backend/**,scenarios/**,config/**}", "maxDuration": 60}},
        "rewrites": [{"source": "/api/:path*", "destination": "/api/index"}],
        "headers": [{"source": "/((?!assets/).*)", "headers": [{"key": "Cache-Control", "value": "no-store"}]}],
    }
    (DEST / "vercel.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    (DEST / ".vercelignore").write_text(".env*\n__pycache__/\n*.pyc\n", encoding="utf-8")
    print(f"Staged {DEST.name}. All 2,016 exported model predictions matched.")


if __name__ == "__main__":
    main()
