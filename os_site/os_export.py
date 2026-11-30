import base64
from io import BytesIO
from contextlib import closing
from xml.sax.saxutils import escape

from PIL import Image as RasterImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer


def image_flowable(data_url, max_width, max_height):
    if not data_url or not data_url.startswith('data:image/'):
        return None
    try:
        data = BytesIO(base64.b64decode(data_url.split(',', 1)[1]))
        with RasterImage.open(data) as image:
            width, height = image.size
            if width * height > 32_000_000:
                return None
            image.thumbnail((1500, 1500))
            normalized = BytesIO()
            image.convert('RGBA').save(normalized, format='PNG')
        normalized.seek(0)
        scale = min(max_width / width, max_height / height)
        result = Image(normalized, width * scale, height * scale)
        result.hAlign = 'LEFT'
        return result
    except (IndexError, ValueError, OSError, RasterImage.DecompressionBombError):
        return None


def make_order_pdf(data):
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, leftMargin=30, rightMargin=30,
                                 topMargin=28, bottomMargin=28, title=data['title'])
    styles = getSampleStyleSheet()
    styles['Heading2'].textColor = colors.HexColor('#36581e')
    elements = []

    def paragraph(value, style='BodyText'):
        elements.append(Paragraph(escape(str(value)).replace('\n', '<br/>'), styles[style]))

    for logo in data['logos']:
        image = image_flowable(logo, 170, 45)
        if image:
            elements.extend((image, Spacer(1, 5)))
    paragraph(data['title'], 'Title')
    for field, value in data['fields']:
        if value:
            paragraph(f'{field}: {value}')
    if data['art']:
        paragraph('Artes e modelos', 'Heading2')
        for model in data['art']:
            image = image_flowable(model['image'], document.width, 235)
            if image:
                elements.append(image)
            paragraph(model['name'] or 'Modelo')
    paragraph('Peças e quantidades', 'Heading2')
    for label, sizes in data['pieces']:
        paragraph(label, 'Heading3')
        if sizes:
            paragraph(sizes)
    if data['totals']:
        paragraph('Totais por categoria', 'Heading2')
        for category, amount in data['totals'].items():
            paragraph(f'{category}: {amount} un.')
        paragraph(f"Total geral: {sum(data['totals'].values())} un.")
    if data['notes']:
        paragraph('Observações', 'Heading2')
        paragraph(data['notes'])
    if data['payment']:
        paragraph('Valores do pedido', 'Heading2')
        for label, amount in data['payment']:
            value = f'{amount:,.2f}'.translate(str.maketrans(',.', '.,'))
            paragraph(f'{label}: R$ {value}')
    document.build(elements)
    output.seek(0)
    return output


def make_order_jpeg(pdf):
    import pypdfium2 as pdfium

    with pdfium.PdfDocument(pdf.getvalue()) as document:
        scale = min(2, 52_000 / (A4[1] * len(document)),
                    (30_000_000 / (A4[0] * A4[1] * len(document))) ** 0.5)
        width, height = [int(dimension * scale + 1) for dimension in A4]
        composite = RasterImage.new('RGB', (width, height * len(document)), 'white')
        for index in range(len(document)):
            with closing(document[index]) as page:
                bitmap = page.render(scale=scale)
                try:
                    composite.paste(bitmap.to_pil().convert('RGB'), (0, index * height))
                finally:
                    bitmap.close()
    output = BytesIO()
    composite.save(output, format='JPEG', quality=90, optimize=True)
    output.seek(0)
    return output
