"""Conditional Deal Token QR code + downloadable PDF generator."""

from __future__ import annotations

import base64
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
import qrcode

from app.models import Deal
from app.utils.domain import mask_phone


def generate_qr_png_bytes(data: str) -> bytes:
    qr = qrcode.QRCode(version=2, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#172522", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_qr_data_url(data: str) -> str:
    b64 = base64.b64encode(generate_qr_png_bytes(data)).decode("ascii")
    return f"data:image/png;base64,{b64}"


def build_deal_token_payload(deal: Deal, base_verify_url: str = "http://localhost:5173/deals/verify") -> dict:
    verify_url = f"{base_verify_url.rstrip('/')}/{deal.deal_token_code}"
    return {
        "deal_id": deal.id,
        "deal_token_code": deal.deal_token_code,
        "status": deal.status,
        "is_conditional": True,
        "disclaimer": "Conditional deal token records mutually confirmed trade terms subject to physical quality inspection. It is NOT proof of payment or completed delivery.",
        "farmer": {
            "name": deal.farmer.profile.full_name,
            "village": deal.farmer.village,
            "district": deal.farmer.district,
            "phone_masked": mask_phone(deal.farmer.profile.phone),
        },
        "buyer": {
            "business_name": deal.buyer.business_name,
            "city": deal.buyer.city,
            "district": deal.buyer.district,
            "verification_status": deal.buyer.verification_status,
            "reliability_score": float(deal.buyer.reliability_score),
        },
        "produce": {
            "crop": deal.lot.crop.name_en,
            "variety": deal.lot.variety_name,
            "declared_quality": deal.lot.declared_quality,
            "confirmed_quantity_kg": float(deal.agreed_quantity_kg),
        },
        "financials": {
            "agreed_price_per_kg": float(deal.agreed_price_per_kg),
            "gross_amount": float(deal.gross_amount),
            "transport_deduction": float(deal.transport_deduction),
            "other_deductions": float(deal.other_deductions),
            "expected_net_amount": float(deal.net_amount),
            "payment_method": deal.payment_method,
            "payment_deadline_at": deal.payment_deadline_at.isoformat(),
        },
        "pickup_location": deal.pickup_location,
        "pickup_scheduled_at": deal.pickup_scheduled_at.isoformat() if deal.pickup_scheduled_at else None,
        "inspection_conditions": deal.inspection_conditions,
        "confirmations": {
            "farmer_confirmed_at": deal.farmer_confirmed_at.isoformat() if deal.farmer_confirmed_at else None,
            "buyer_confirmed_at": deal.buyer_confirmed_at.isoformat() if deal.buyer_confirmed_at else None,
        },
        "verify_url": verify_url,
        "qr_data_url": generate_qr_data_url(verify_url),
        "revisions_count": len(deal.revisions),
    }


def generate_deal_token_pdf(deal: Deal, base_verify_url: str = "http://localhost:5173/deals/verify") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4

    forest = colors.HexColor("#166534")
    sage = colors.HexColor("#84A98C")
    amber = colors.HexColor("#D97706")
    charcoal = colors.HexColor("#172522")
    bg_soft = colors.HexColor("#F8FAF7")

    # Top header banner
    c.setFillColor(forest)
    c.rect(0, h - 42 * mm, w, 42 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(18 * mm, h - 18 * mm, "RythuSaarathi")
    c.setFont("Helvetica", 10)
    c.drawString(18 * mm, h - 25 * mm, "Conditional Agricultural Deal Token  |  One call. Multiple buyers. Better opportunities.")
    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(w - 18 * mm, h - 18 * mm, deal.deal_token_code)
    c.setFont("Helvetica", 9)
    c.drawRightString(w - 18 * mm, h - 25 * mm, f"Status: {deal.status.replace('_', ' ')}")

    # Conditional disclaimer box
    y = h - 54 * mm
    c.setFillColor(colors.HexColor("#FEF3C7"))
    c.setStrokeColor(amber)
    c.roundRect(18 * mm, y - 11 * mm, w - 36 * mm, 14 * mm, 3, fill=1, stroke=1)
    c.setFillColor(charcoal)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(22 * mm, y - 2.5 * mm, "IMPORTANT NOTICE:")
    c.setFont("Helvetica", 8)
    c.drawString(22 * mm, y - 7.5 * mm, "This token records mutually confirmed trade terms subject to physical quality inspection. NOT proof of payment or delivery.")

    # Parties card
    y -= 24 * mm
    c.setFillColor(bg_soft)
    c.setStrokeColor(sage)
    c.roundRect(18 * mm, y - 28 * mm, (w - 40 * mm) / 2, 32 * mm, 3, fill=1, stroke=1)
    c.roundRect(22 * mm + (w - 40 * mm) / 2, y - 28 * mm, (w - 40 * mm) / 2, 32 * mm, 3, fill=1, stroke=1)

    c.setFillColor(forest)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(22 * mm, y - 2 * mm, "SELLER (FARMER)")
    c.drawString(26 * mm + (w - 40 * mm) / 2, y - 2 * mm, "BUYER (VERIFIED)")

    c.setFillColor(charcoal)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(22 * mm, y - 9 * mm, deal.farmer.profile.full_name)
    c.drawString(26 * mm + (w - 40 * mm) / 2, y - 9 * mm, deal.buyer.business_name)
    c.setFont("Helvetica", 9)
    c.drawString(22 * mm, y - 15 * mm, f"{deal.farmer.village}, {deal.farmer.district}")
    c.drawString(22 * mm, y - 21 * mm, f"Phone: {mask_phone(deal.farmer.profile.phone)}")
    c.drawString(26 * mm + (w - 40 * mm) / 2, y - 15 * mm, f"{deal.buyer.city}, {deal.buyer.district}")
    c.drawString(26 * mm + (w - 40 * mm) / 2, y - 21 * mm, f"Reliability: {deal.buyer.reliability_score}/100 ({deal.buyer.verification_status})")

    # Produce & Financial breakdown
    y -= 42 * mm
    c.setFillColor(forest)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(18 * mm, y, "Confirmed Produce & Financial Breakdown")
    y -= 4 * mm
    c.setStrokeColor(sage)
    c.line(18 * mm, y, w - 18 * mm, y)

    rows = [
        ("Crop & Variety", f"{deal.lot.crop.name_en} — {deal.lot.variety_name}"),
        ("Declared Quality (Farmer)", f"{deal.lot.declared_quality} ({deal.lot.dryness_status})"),
        ("Confirmed Quantity", f"{deal.agreed_quantity_kg:,.2f} kg"),
        ("Agreed Price per kg", f"INR {deal.agreed_price_per_kg:,.2f}"),
        ("Gross Amount", f"INR {deal.gross_amount:,.2f}"),
        ("Less: Transport Deduction", f"- INR {deal.transport_deduction:,.2f}"),
        ("Less: Other Agreed Deductions", f"- INR {deal.other_deductions:,.2f}"),
        ("EXPECTED NET EARNINGS", f"INR {deal.net_amount:,.2f}"),
    ]
    y -= 9 * mm
    for idx, (label, val) in enumerate(rows):
        is_total = idx == len(rows) - 1
        if is_total:
            c.setFillColor(colors.HexColor("#DCFCE7"))
            c.rect(18 * mm, y - 3 * mm, w - 36 * mm, 9 * mm, fill=1, stroke=0)
            c.setFillColor(forest)
            c.setFont("Helvetica-Bold", 11)
        else:
            c.setFillColor(charcoal)
            c.setFont("Helvetica", 9.5)
        c.drawString(21 * mm, y, label)
        c.drawRightString(w - 21 * mm, y, val)
        y -= 8.5 * mm

    # Terms & Conditions
    y -= 6 * mm
    c.setFillColor(forest)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(18 * mm, y, "Pickup, Payment & Inspection Terms")
    y -= 8 * mm
    c.setFillColor(charcoal)
    c.setFont("Helvetica", 9)
    terms = [
        f"Payment Method: {deal.payment_method}",
        f"Payment Deadline: {deal.payment_deadline_at.strftime('%Y-%m-%d %H:%M UTC')}",
        f"Pickup Location: {deal.pickup_location[:95]}",
        f"Inspection Condition: {deal.inspection_conditions[:95]}",
        f"Farmer Confirmed At: {deal.farmer_confirmed_at.strftime('%Y-%m-%d %H:%M UTC') if deal.farmer_confirmed_at else 'Pending'}",
        f"Buyer Confirmed At: {deal.buyer_confirmed_at.strftime('%Y-%m-%d %H:%M UTC') if deal.buyer_confirmed_at else 'Pending'}",
    ]
    for line in terms:
        c.drawString(20 * mm, y, line)
        y -= 6.5 * mm

    # QR code
    verify_url = f"{base_verify_url.rstrip('/')}/{deal.deal_token_code}"
    qr_png = generate_qr_png_bytes(verify_url)
    qr_reader = ImageReader(io.BytesIO(qr_png))
    c.drawImage(qr_reader, 18 * mm, 24 * mm, width=32 * mm, height=32 * mm)
    c.setFont("Helvetica-Bold", 9)
    c.setFillColor(forest)
    c.drawString(54 * mm, 48 * mm, "Verify Token Authenticity")
    c.setFont("Helvetica", 8)
    c.setFillColor(charcoal)
    c.drawString(54 * mm, 42 * mm, "Scan QR code to verify current deal status and agreed terms.")
    c.drawString(54 * mm, 36 * mm, verify_url)
    if deal.is_demo:
        c.setFillColor(amber)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(54 * mm, 29 * mm, "DEMO RECORD — FICTIONAL DATA FOR DEMONSTRATION")

    # Footer
    c.setFillColor(colors.HexColor("#6B7280"))
    c.setFont("Helvetica", 7.5)
    c.drawString(18 * mm, 12 * mm, "Generated by RythuSaarathi AI Voice Auction Marketplace. Keep for dispute & inspection tracking.")
    c.showPage()
    c.save()
    return buf.getvalue()
