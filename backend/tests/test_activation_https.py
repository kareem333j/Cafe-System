"""Run the activation endpoint on loopback with a test-only TLS trust anchor."""

import json
import ssl
from datetime import UTC, datetime, timedelta
from http.client import HTTPSConnection
from ipaddress import IPv4Address
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4
from wsgiref.simple_server import make_server

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth.models import Permission, User
from django.core.wsgi import get_wsgi_application
from django.test import TransactionTestCase

from core.src.modules.platform.infrastructure.activation import issue
from core.src.modules.platform.models import ActivationTrial, TrialEvent
from core.src.modules.tenancy.models import Tenant

from .test_activation import device_request


def contexts(home: Path) -> tuple[ssl.SSLContext, ssl.SSLContext]:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(minutes=10))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(IPv4Address("127.0.0.1"))]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    chain = home / "server.pem"
    chain.write_bytes(
        pem
        + key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(chain)
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.load_verify_locations(cadata=pem.decode("ascii"))
    return server, client


class ActivationHTTPS(TransactionTestCase):
    def test_reconnect_and_recover(self) -> None:
        actor = User.objects.create_user("issuer")
        actor.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="platform", codename="add_activationtrial"
            )
        )
        tenant = Tenant.objects.create(name="Test Cafe", plan="standard")
        token = issue(actor.pk, tenant.pk, uuid4(), "standard", "online")
        device = ec.generate_private_key(ec.SECP256R1())
        attempt = str(uuid4())
        with (
            TemporaryDirectory() as tmp,
            make_server("127.0.0.1", 0, get_wsgi_application()) as server,
        ):
            tls, trust = contexts(Path(tmp))
            server.socket = tls.wrap_socket(server.socket, server_side=True)
            server.base_environ["HTTPS"] = "on"
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def post(
                data: dict[str, str],
                expected: int = 200,
                context: ssl.SSLContext = trust,
            ) -> dict[str, str]:
                connection = HTTPSConnection(
                    "127.0.0.1", server.server_port, timeout=6, context=context
                )
                try:
                    connection.request(
                        "POST",
                        "/api/v1/platform/activation/",
                        json.dumps(data),
                        {"Content-Type": "application/json"},
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, expected)
                    result: dict[str, str] = json.loads(response.read())
                    return result
                finally:
                    connection.close()

            try:
                reserve = device_request(token, device, attempt)
                with self.assertRaises(ssl.SSLCertVerificationError):
                    post(reserve, context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
                challenge = post(reserve)["challenge"]
                post(device_request(token, device, attempt, challenge))
                recovered = post(device_request(token, device, attempt))
                self.assertEqual(
                    recovered["receipt"], str(ActivationTrial.objects.get().pk)
                )
                self.assertEqual(
                    TrialEvent.objects.filter(action="activated").count(), 1
                )
                post(
                    device_request(
                        token, ec.generate_private_key(ec.SECP256R1()), attempt
                    ),
                    403,
                )
                tenant.suspended = True
                tenant.save(update_fields=["suspended"])
                post(reserve, 403)
            finally:
                server.shutdown()
                thread.join()
