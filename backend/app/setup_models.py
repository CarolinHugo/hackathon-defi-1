"""Download the small background segmentation model once, before offline use."""

from rembg.sessions.u2netp import U2netpSession

if __name__ == "__main__":
    print(U2netpSession.download_models())
