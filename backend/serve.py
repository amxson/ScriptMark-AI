"""Run the application:  python serve.py [--port 8000] [--https]

--https serves HTTPS with TLS 1.3 only (NFR-06), using a certificate made on this computer and signed by
itself, so a browser warns until the certificate is trusted. A deployed server needs a real certificate.
"""
import argparse
import datetime as dt
import ipaddress
import ssl
from pathlib import Path

import uvicorn

CERTS = Path(__file__).resolve().parents[1] / "certs"


def make_certificate() -> tuple[Path, Path]:
    cert_file, key_file = CERTS / "localhost.crt", CERTS / "localhost.key"
    if cert_file.is_file() and key_file.is_file():
        return cert_file, key_file
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    CERTS.mkdir(exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    today = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(today - dt.timedelta(days=1))
            .not_valid_after(today + dt.timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName(
                [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .sign(key, hashes.SHA256()))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_file, key_file


def config(port: int, https: bool) -> uvicorn.Config:
    extra = {}
    if https:
        cert, key = make_certificate()
        extra = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
    built = uvicorn.Config("app.main:app", host="127.0.0.1", port=port, **extra)
    built.load()
    if https:
        built.ssl.minimum_version = ssl.TLSVersion.TLSv1_3
    return built


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--port", type=int, default=8000)
    args.add_argument("--https", action="store_true")
    chosen = args.parse_args()
    uvicorn.Server(config(chosen.port, chosen.https)).run()
