"""Secure connections. Post-quantum key exchange (hybrid X25519 + ML-KEM-768) is used wherever the OpenSSL built into this copy of the
app supports it (OpenSSL 3.5 or newer turns it on by default); older builds fall back to the normal X25519/ECDHE exchange."""
import ssl

PQ_GROUPS = "X25519MLKEM768:X25519:secp256r1:secp384r1"


def pq_capable():
    return ssl.OPENSSL_VERSION_INFO >= (3, 5, 0, 0, 0)


def context():
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if pq_capable() and hasattr(ctx, "set_groups"):  # newer Pythons let us ask for it explicitly; OpenSSL 3.5 already prefers it
        try:
            ctx.set_groups(PQ_GROUPS)
        except Exception:
            pass
    return ctx


def status():
    return {"openssl": ssl.OPENSSL_VERSION, "post_quantum": pq_capable(),
            "note": "Post-quantum key exchange (X25519MLKEM768) is on for mail, Discord and update connections wherever the other side supports it."
            if pq_capable() else f"This build uses {ssl.OPENSSL_VERSION}, which predates post-quantum key exchange; connections use standard TLS 1.2/1.3."}
