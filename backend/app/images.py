import io

from PIL import Image, ImageOps


def control_image(image: Image.Image) -> bytes:
    # Whiten photographed paper so its edges are not interpreted as furniture.
    lines = image.convert("L").point(lambda value: max(0, min(255, round((value - 60) * 255 / 150)))).convert("RGB")
    resized = ImageOps.contain(lines, (448, 448), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (512, 512), "white")
    canvas.paste(resized, ((512 - resized.width) // 2, (512 - resized.height) // 2))
    stream = io.BytesIO()
    canvas.save(stream, "PNG")
    return stream.getvalue()
