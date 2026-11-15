"""Start the app:  python -m app            (study mode, config/study.yaml)
                   python -m app --config config/demo.yaml     (demo mode)
                   python -m app --db data/dummy/dummy.db      (look at another database)
"""
import argparse

import uvicorn

from app import config
from app.server import create_app

parser = argparse.ArgumentParser(description="Ask Less, Undo More: study app")
parser.add_argument("--config", default=None, help="YAML config file (default: config/study.yaml)")
parser.add_argument("--db", default=None, help="use this database file instead of the one in the config")
parser.add_argument("--port", type=int, default=None, help="override the port from the config")
args = parser.parse_args()

cfg = config.load(args.config, args.db)
server = cfg.get("server", {})
host, port = server.get("host", "127.0.0.1"), args.port or server.get("port", 8000)
print(f"Mode: {cfg.get('mode', 'study')}   Config: {cfg['_config_path']}")
print(f"Open http://{host}:{port} in a browser. Press Ctrl+C to stop.")
uvicorn.run(create_app(cfg), host=host, port=port, log_level="warning")
