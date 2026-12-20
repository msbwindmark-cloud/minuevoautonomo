import base64
from io import BytesIO

import qrcode


def qr_data_uri(texto):
    """Genera un QR como data URI PNG (base64) para incrustar en HTML/PDF."""
    if not texto:
        return ''
    qr = qrcode.QRCode(version=None, box_size=6, border=2)
    qr.add_data(texto)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    b64 = base64.b64encode(buffer.getvalue()).decode('ascii')
    return f'data:image/png;base64,{b64}'


def qr_factura(factura, url_absoluta=''):
    lineas = [
        f"Factura: {factura.numero_completo}",
        f"Fecha: {factura.fecha_expedicion.strftime('%d/%m/%Y') if factura.fecha_expedicion else ''}",
        f"Cliente: {factura.cliente.nombre}",
        f"Total: {factura.total:.2f} EUR",
        f"Estado: {factura.get_estado_display()}",
    ]
    if url_absoluta:
        lineas.append(f"URL: {url_absoluta}")
    return qr_data_uri('\n'.join(lineas))


def qr_cliente(cliente):
    # vCard simple
    nombre = (cliente.nombre or '').strip()
    partes = nombre.split(' ', 1)
    apellido = partes[1] if len(partes) > 1 else ''
    nombre_pila = partes[0] if partes else nombre
    vcard = [
        'BEGIN:VCARD',
        'VERSION:3.0',
        f'N:{apellido};{nombre_pila};;;',
        f'FN:{nombre}',
    ]
    if getattr(cliente, 'email', ''):
        vcard.append(f'EMAIL:{cliente.email}')
    if getattr(cliente, 'telefono', ''):
        vcard.append(f'TEL:{cliente.telefono}')
    if getattr(cliente, 'direccion', ''):
        vcard.append(f'ADR:;;{cliente.direccion};;;;')
    if getattr(cliente, 'nif_cif', ''):
        vcard.append(f'NOTE:NIF/CIF {cliente.nif_cif}')
    vcard.append('END:VCARD')
    return qr_data_uri('\n'.join(vcard))
