"""Decode QR symbols in a local image without granting their text authority."""
from pathlib import Path
from PIL import Image
import zxingcpp


def decode_qr(path):
    with Image.open(Path(path)) as image:
        result = zxingcpp.read_barcode(image)
    if result and result.format == zxingcpp.BarcodeFormat.QRCode:
        return result.text
    return None
