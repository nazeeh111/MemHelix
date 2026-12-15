"""Public, generated inputs for the demo. No network, local documents or photos needed."""

from io import BytesIO

from PIL import Image, ImageDraw

from .media import PALETTE


def swatch(name="teal", serial=1):
    image = Image.new("RGB", (320, 200), "#f3efe5")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((14, 14, 305, 158), radius=8, fill=PALETTE[name])
    draw.text((16, 169), f"REFERENCE  {serial:04d}", fill="#152b39")
    data = BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def document(*lines):
    """Single-page PDF with a selectable text layer, generated using the standard PDF font."""
    stream = "BT /F1 13 Tf 52 724 Td 23 TL\n"
    for line in lines:
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream += f"({escaped}) Tj T*\n"
    stream += "ET\n"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}endstream",
    ]
    pdf = "%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{i} 0 obj\n{obj}\nendobj\n"
    xref = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    pdf += "".join(f"{pos:010d} 00000 n \n" for pos in offsets)
    pdf += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return pdf.encode("ascii")
