"""F-08: the init container of the CloudNativePG operator waits until the Kubernetes API answers."""
import http.server
import os
import pathlib
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time

import pytest

yaml = pytest.importorskip("yaml")
FOLDER = pathlib.Path(__file__).parents[1] / "deploy/cnpg-operator"
pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl creates the certificates")


def pod():
    return yaml.safe_load((FOLDER / "wait-for-api.yaml").read_text())["spec"]["template"]["spec"]


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
    folder = tmp_path_factory.mktemp("ca")
    for name in ("api", "other"):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", f"/CN={name}",
                        "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", folder / f"{name}.key", "-out", folder / f"{name}.crt"],
                       check=True, capture_output=True)
    return folder


class Api:
    """A Kubernetes API that answers with the given results, one per connection. The last one stays."""

    def __init__(self, folder, *results):
        self.results, self.requests = list(results), []
        self.tls = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        self.tls.load_cert_chain(folder / "api.crt", folder / "api.key")
        self.socket = socket.create_server(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        api = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                api.requests.append((self.path, self.headers.get("Authorization")))
                self.send_response(self.server)
                self.end_headers()

            def log_message(self, *args):
                pass

        while True:
            connection, address = self.socket.accept()
            result = self.results.pop(0) if len(self.results) > 1 else self.results[0]
            try:
                if result == "hang":
                    time.sleep(0.5)
                elif result != "close":
                    connection = self.tls.wrap_socket(connection, server_side=True)
                    Handler(connection, address, result)
            except OSError:
                pass
            connection.close()


def start(folder, port, ca="api"):
    command = pod()["initContainers"][0]["command"]
    script = command[-1]
    for old, new in [("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt", (folder / f"{ca}.crt").as_posix()),
                     ("timeout=5", "timeout=0.3"), ("time.sleep(2)", "time.sleep(0.05)")]:
        assert script.count(old) == 1
        script = script.replace(old, new)
    return subprocess.Popen([sys.executable, *command[1:-1], script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env={**os.environ, "KUBERNETES_SERVICE_HOST": "127.0.0.1", "KUBERNETES_SERVICE_PORT": str(port)})


@pytest.mark.parametrize("results,attempts", [
    ((200,), 1), (("hang", 200), 2), (("close", "hang", "close", 200), 4),                          # HA-06.6b: the first attempt timed out
    ((500, 503, 429, 200), 4), ((401,), 1), ((403,), 1), (("close",) * 40 + (200,), 41)])           # longer than the 15 attempts of the lab
def test_waits_until_the_api_is_ready(certificates, results, attempts):
    api = Api(certificates, *results)
    out, err = start(certificates, api.port).communicate(timeout=30)
    assert err == "" and out.splitlines()[-1] == f"Kubernetes API ready, attempt {attempts}"
    assert len(out.splitlines()) == attempts
    assert set(api.requests) == {("/readyz", None)}                                                 # no token leaves the pod


def test_waits_while_nothing_listens(certificates):
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
    process = start(certificates, port)
    time.sleep(1)
    assert process.poll() is None
    process.kill()
    assert "attempt 2: ConnectionRefusedError" in process.communicate()[0]


def test_wrong_certificate_ends_with_a_clear_message(certificates):
    out, err = (process := start(certificates, Api(certificates, 200).port, ca="other")).communicate(timeout=30)
    assert process.returncode == 1 and out == "" and "certificate of the Kubernetes API is not valid" in err


def test_container_is_restricted_and_gets_no_token():
    spec = pod()
    container, = spec["initContainers"]
    context = container["securityContext"]
    assert context["runAsNonRoot"] and context["readOnlyRootFilesystem"] and not context["allowPrivilegeEscalation"]
    assert context["capabilities"] == {"drop": ["ALL"]} and "containers" not in spec
    assert spec["volumes"] == [{"name": "kube-ca", "configMap": {"name": "kube-root-ca.crt"}}]
    # Without this mount, Kubernetes adds the token of the service account to every container.
    assert "/var/run/secrets/kubernetes.io/serviceaccount" in [m["mountPath"] for m in container["volumeMounts"]]


def test_three_operators():
    values = yaml.safe_load((FOLDER / "values.yaml").read_text())
    assert values["replicaCount"] == 3 and values["podDisruptionBudget"]["enabled"]
    # three nodes with one operator each leave no place for a fourth one during an update
    assert values["updateStrategy"]["rollingUpdate"] == {"maxSurge": 0, "maxUnavailable": 1}
    (spread,) = values["topologySpreadConstraints"]
    assert (spread["whenUnsatisfiable"], spread["nodeTaintsPolicy"], spread["matchLabelKeys"]) == (
        "DoNotSchedule", "Honor", ["pod-template-hash"])
