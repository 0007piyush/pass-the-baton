"""Windows background launcher for the local API and scheduler."""
from pathlib import Path
import logging
import uvicorn

def main():
    logs = Path(__file__).resolve().parent.parent / "data" / "relay.log"
    logging.basicConfig(filename=logs, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8765, log_config=None)

if __name__ == "__main__":
    main()

