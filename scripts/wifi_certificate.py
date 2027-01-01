"""Create a local HTTPS certificate for a Wi-Fi address."""
from datetime import datetime, timedelta, timezone


def certificate_files(address, directory):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    directory.mkdir(parents=True, exist_ok=True)
    root_file = directory / "Product-Inspector-Root.cer"
    key_file = directory / "server-key.pem"
    cert_file = directory / "server-chain.pem"
    now = datetime.now(timezone.utc)
    if all(path.is_file() for path in (root_file, key_file, cert_file)):
        cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
        if cert.not_valid_after_utc > now:
            return root_file, cert_file, key_file

    root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Product Inspector Wi-Fi ({address})")])
    root_key = ec.generate_private_key(ec.SECP256R1())
    server_key = ec.generate_private_key(ec.SECP256R1())

    def certificate(subject, issuer, key, days):
        return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=days)))

    root = (certificate(root_name, root_name, root_key, 365)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(root_key.public_key()), critical=False)
            .sign(root_key, hashes.SHA256()))
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(address))])
    leaf = (certificate(leaf_name, root_name, server_key, 180)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(address)]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()), critical=False)
            .sign(root_key, hashes.SHA256()))

    root_file.write_bytes(root.public_bytes(serialization.Encoding.DER))
    key_file.write_bytes(server_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()))
    cert_file.write_bytes(leaf.public_bytes(serialization.Encoding.PEM) +
                          root.public_bytes(serialization.Encoding.PEM))
    return root_file, cert_file, key_file
