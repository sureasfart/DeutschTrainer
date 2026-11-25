"""Verify the distributed executable with an isolated database."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen


def main(executable):
    with tempfile.TemporaryDirectory() as temp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        process = subprocess.Popen([executable, "--port", str(port), "--database", str(Path(temp)/"test.db"), "--no-browser"])
        def api(key, **values):
            req = Request(origin+"/api/"+key, data=json.dumps(values).encode(), headers={"X-Trainer":"web"})
            with urlopen(req, timeout=30) as response:
                return json.load(response)
        try:
            for _ in range(180):
                if process.poll() is not None:
                    raise RuntimeError("Application exited during startup")
                try:
                    with urlopen(origin + "/app-id", timeout=2) as response:
                        assert response.read() == b"DeutschTrainer-Web/1"
                    break
                except OSError:
                    time.sleep(.5)
            for name in ("", "app.js", "style.css", "icon.svg"):
                with urlopen(origin+"/"+name) as response:
                    assert response.read()
            state = api("state")
            lib = state["library"]
            assert api("cards",library=lib)["count"] == 1077
            pack = api("round",library=lib,filters=state["filters"])
            answer = dict(library=lib,round=pack["round"],index=0,response="wrong-test-answer")
            assert not api("answer",**answer)["correct"]
            assert api("answer",**answer)["stats"]["today"] == 1
            assert len(api("mistakes",library=lib)) == 1
            state = api("switch",library=lib,id="de-noun-forms")
            pack = api("round",library=state["library"],filters={**state["filters"],"category":"名词","noun_mode":"只填复数"})
            assert pack["total"] == 100 and pack["question"]["direction"] == "德语词形"
            assert api("reference",library=state["library"],section=state["sections"][0])["table"][1]
            api("quit")
            assert process.wait(timeout=15) == 0
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait()


if __name__ == "__main__":
    main(sys.argv[1])
