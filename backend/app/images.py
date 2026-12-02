import io

from PIL import Image, ImageOps, ImageDraw, ImageFilter, ImageChops


def control_image(image: Image.Image) -> bytes:
    # Whiten photographed paper so its edges are not interpreted as furniture.
    lines = (
        image.convert("L")
        .point(lambda value: max(0, min(255, round((value - 60) * 255 / 150))))
        .convert("RGB")
    )
    resized = ImageOps.contain(lines, (448, 448), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (512, 512), "white")
    canvas.paste(resized, ((512 - resized.width) // 2, (512 - resized.height) // 2))
    stream = io.BytesIO()
    canvas.save(stream, "PNG")
    return stream.getvalue()


def trim_frame(image: Image.Image):
    image = image.convert("RGB")
    corners = [
        image.getpixel(p)
        for p in (
            (0, 0),
            (image.width - 1, 0),
            (0, image.height - 1),
            (image.width - 1, image.height - 1),
        )
    ]
    whole = (0, 0, image.width, image.height)
    if any(
        max(abs(a - b) for a, b in zip(corners[0], pixel)) > 12 for pixel in corners[1:]
    ):
        return image, whole
    difference = ImageChops.difference(
        image, Image.new("RGB", image.size, corners[0])
    ).convert("L")
    bounds = difference.point(lambda v: 255 if v > 12 else 0).getbbox()
    if (
        not bounds
        or (bounds[2] - bounds[0]) * (bounds[3] - bounds[1])
        < image.width * image.height * 0.1
    ):
        return image, whole
    return image.crop(bounds), bounds


def cutout(image: Image.Image) -> Image.Image:
    from rembg.sessions.u2netp import U2netpSession

    if U2netpSession.resolve_existing("u2netp.onnx") is None:
        raise RuntimeError(
            "Le modèle de détourage local est absent. Lancez pnpm setup:models avant la mise en situation."
        )
    from rembg import new_session, remove

    session = new_session("u2netp", providers=["CPUExecutionProvider"])
    region, bounds = trim_frame(image)
    region_mask = remove(region, session=session, only_mask=True)
    mask = Image.new("L", image.size, 0)
    mask.paste(region_mask, (bounds[0], bounds[1]))
    mask = mask.point(lambda v: 0 if v < 8 else 255 if v > 240 else v)
    foreground = image.convert("RGBA")
    foreground.putalpha(mask)
    return foreground


def compose_scene(foreground: Image.Image, background: Image.Image) -> Image.Image:
    canvas = background.convert("RGBA").resize(
        foreground.size, Image.Resampling.LANCZOS
    )
    bbox = foreground.getchannel("A").point(lambda v: 255 if v >= 128 else 0).getbbox()
    if not bbox:
        raise RuntimeError(
            "La chaise n’a pas pu être détourée. Essayez un rendu studio plus contrasté."
        )
    x0, _, x1, y1 = bbox
    shadow = Image.new("RGBA", foreground.size)
    draw = ImageDraw.Draw(shadow)
    draw.ellipse(
        (x0, y1 - 14, x1, min(foreground.height, y1 + 8)), fill=(30, 25, 20, 70)
    )
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(10)))
    return Image.alpha_composite(canvas, foreground).convert("RGB")
