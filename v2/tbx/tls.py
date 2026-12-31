"""Secure-connection settings for IMAP/HTTPS. Uses post-quantum key exchange (hybrid X25519 + ML-KEM-768) when the bundled
OpenSSL supports it (3.5+), otherwise standard TLS. Safe on old Pythons: every newer-only call is guarded.
"""
import ssl


def pq_capable():
    try:
        return ssl.OPENSSL_VERSION_INFO >= (3, 5, 0, 0, 0)
    except Exception:
        return False


def context():
    ctx = ssl.create_default_context()
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    except Exception:
        pass
    if pq_capable() and hasattr(ctx, "set_groups"):
        try:
            ctx.set_groups("X25519MLKEM768:X25519:secp256r1:secp384r1")
        except Exception:
            pass
    return ctx


def status():
    pq = pq_capable()
    return {"openssl": ssl.OPENSSL_VERSION, "post_quantum": pq,
            "note": ("Post-quantum key exchange is on where the server supports it." if pq
                     else f"{ssl.OPENSSL_VERSION}: standard TLS (update Python for post-quantum).")}
