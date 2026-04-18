from django.shortcuts import render
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.generics import RetrieveAPIView
from rest_framework import status
from .models import Name
from .serializers import *
from django.http import HttpResponse
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.pagesizes import A4
from reportlab.lib.pagesizes import landscape
from reportlab.platypus import HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_LEFT
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from .models import Citizen, Schemes
import json
from io import BytesIO
# Create your views here.


class CitizenCreateAPIView(APIView):
    def post(self, request):
        serializer = CitizenSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class CitizenByAadhaarAPIView(RetrieveAPIView):
    queryset = Citizen.objects.all()
    serializer_class = CitizenSerializer
    lookup_field = "aadhaar_card"  


from rest_framework.generics import ListAPIView

class SchemesListAPIView(ListAPIView):
    """Returns all schemes — used by frontend to populate the dropdown."""
    queryset = Schemes.objects.all().order_by("schemes")
    serializer_class = SchemesSerializer


from django.http import HttpResponse
from django.shortcuts import get_object_or_404

from reportlab.platypus import (
    SimpleDocTemplate,
    Table,
    TableStyle,
    Paragraph,
    Spacer
)




# ================= PDF VIEW =================

def citizen_pdf(request, aadhaar):

    citizen = get_object_or_404(Citizen, aadhaar_card=aadhaar)

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="Citizen_{aadhaar}.pdf"'
    )

    # ================= DOCUMENT =================

    doc = SimpleDocTemplate(
        response,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    elements = []

    styles = getSampleStyleSheet()

    # ================= HEADING =================

    heading_style = styles["Heading1"]
    heading_style.alignment = 1  # center

    elements.append(Paragraph("Personal Information Record", heading_style))
    elements.append(Spacer(1, 12))

    # ================= WRAP STYLE (IMPORTANT FIX) =================

    wrap_style = ParagraphStyle(
        name="WrapStyle",
        fontSize=10,
        leading=14,
        alignment=TA_LEFT,
        wordWrap="LTR",
    )

    label_style = ParagraphStyle(
        name="LabelStyle",
        parent=wrap_style,
        fontName="Helvetica-Bold",
    )

    # ================= DATA =================

    # Resolve Head's Name from relation_aadhaar
    if citizen.relation_type == "HEAD" or not citizen.relation_aadhaar:
        head_name = citizen.name or "-"
    else:
        head_citizen = Citizen.objects.filter(
            aadhaar_card=citizen.relation_aadhaar
        ).first()
        head_name = (head_citizen.name if head_citizen else None) or "-"

    fields = [
        "aadhaar_card",
        "name",
        "relation_type",
        "relation_aadhaar",
        "ward",
        "gpu",
        "district",
        "coi",
        "voter_id",
        "bank_number",
        "contact_no",
        "qualification",
        "profession",
        "home_category",
        "professional_details",
        "land_details",
        "schemes_applied",
        "health_status",
    ]

    table_data = []

    # ⭐ Head's Name always appears first
    table_data.append([
        Paragraph("Head's Name", label_style),
        Paragraph(head_name, wrap_style),
    ])

    for field in fields:
        label = field.replace("_", " ").title()
        value = getattr(citizen, field) or "-"

        table_data.append([
            Paragraph(label, label_style),
            Paragraph(str(value), wrap_style),
        ])

    # ================= TABLE =================

    table = Table(
        table_data,
        colWidths=[170, 330],   # ⭐ FIXED WIDTH = WRAPPING WORKS
        repeatRows=0,
    )

    table.setStyle(TableStyle([

        # background label column
        ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),

        # borders
        ("GRID", (0, 0), (-1, -1), 1, colors.black),

        # padding
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),

        # ⭐ IMPORTANT: keep text aligned when rows grow
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))

    elements.append(table)

    # ================= BUILD PDF =================

    doc.build(elements)

    return response

# this is get fam  view






def get_family(request, aadhaar):

    try:
        person = Citizen.objects.get(aadhaar_card=aadhaar)
    except Citizen.DoesNotExist:
        return JsonResponse({"error": "Citizen not found"}, status=404)

    # -----------------------------------
    # STEP 1 — Identify Family Head
    # -----------------------------------

    if person.relation_type == "HEAD":
        head = person
    else:
        head = Citizen.objects.filter(
            aadhaar_card=person.relation_aadhaar
        ).first() or person

    # -----------------------------------
    # STEP 2 — Collect Family Members
    # -----------------------------------

    family_members = (
        Citizen.objects.filter(relation_aadhaar=head.aadhaar_card)
        | Citizen.objects.filter(aadhaar_card=head.aadhaar_card)
    ).distinct()

    # -----------------------------------
    # STEP 3 — Categorize (FIXED)
    # -----------------------------------

    wives = []
    children = []
    members = []

    for m in family_members:

        data = {
            "name": m.name,
            "aadhaar": m.aadhaar_card,
            "relation_type": m.relation_type,
        }

        members.append(data)

        # ✅ Wife must belong to THIS head
        if (
            m.relation_type == "WO"
            and m.relation_aadhaar == head.aadhaar_card
        ):
            wives.append(data)

        # ✅ Child must belong to THIS head
        elif (
            m.relation_type in ["SO", "DO"]
            and m.relation_aadhaar == head.aadhaar_card
        ):
            children.append(data)

    # -----------------------------------
    # STEP 4 — Detect Parents (Upper Tree)
    # -----------------------------------

    father = None
    mother = None

    if head.relation_type != "HEAD" and head.relation_aadhaar:

        parent = Citizen.objects.filter(
            aadhaar_card=head.relation_aadhaar
        ).first()

        if parent:
            father = {
                "name": parent.name,
                "aadhaar": parent.aadhaar_card,
                "relation_type": parent.relation_type,
            }

            mother_obj = Citizen.objects.filter(
                relation_type="WO",
                relation_aadhaar=parent.aadhaar_card
            ).first()

            if mother_obj:
                mother = {
                    "name": mother_obj.name,
                    "aadhaar": mother_obj.aadhaar_card,
                    "relation_type": mother_obj.relation_type,
                }

    # -----------------------------------
    # STEP 5 — Response
    # -----------------------------------

    response = {
        "family_head": head.name,
        "total_members": family_members.count(),
        "children_count": len(children),
        "father": father,
        "mother": mother,
        "wives": wives,
        "children": children,
        "members": members,
    }

    return JsonResponse(response)



# # Family pdf generator 
# def family_pdf(request, aadhaar):

#     # -----------------------------------
#     # Get Family JSON from existing API
#     # -----------------------------------
#     family_response = get_family(request, aadhaar)

#     if family_response.status_code != 200:
#         return family_response

#     data = json.loads(family_response.content)

#     # -----------------------------------
#     # Create PDF Buffer
#     # -----------------------------------
#     buffer = BytesIO()

#     doc = SimpleDocTemplate(
#         buffer,
#         pagesize=A4,
#         rightMargin=20,
#         leftMargin=20,
#         topMargin=20,
#         bottomMargin=20,
#     )

#     styles = getSampleStyleSheet()

#     title_style = ParagraphStyle(
#         "TitleStyle",
#         parent=styles["Heading1"],
#         alignment=1,
#         spaceAfter=15,
#     )

#     section_style = ParagraphStyle(
#         "SectionStyle",
#         parent=styles["Heading2"],
#         spaceBefore=10,
#         spaceAfter=8,
#     )

#     normal = styles["Normal"]

#     elements = []

#     # -----------------------------------
#     # TITLE
#     # -----------------------------------
#     elements.append(
#         Paragraph("Family Information Report", title_style)
#     )

#     # -----------------------------------
#     # BASIC INFO
#     # -----------------------------------
#     summary_data = [
#         ["Family Head", data["family_head"]],
#         ["Total Members", data["total_members"]],
#         ["Children Count", data["children_count"]],
#     ]

#     summary_table = Table(summary_data, colWidths=[150, 300])
#     summary_table.setStyle(TableStyle([
#         ("GRID", (0,0), (-1,-1), 1, colors.black),
#         ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
#         ("FONTNAME", (0,0), (-1,-1), "Helvetica"),
#         ("PADDING", (0,0), (-1,-1), 6),
#     ]))

#     elements.append(summary_table)
#     elements.append(Spacer(1,12))

#     # -----------------------------------
#     # PARENTS
#     # -----------------------------------
#     elements.append(Paragraph("Parents", section_style))

#     parent_data = [
#         ["Relation", "Name", "Aadhaar"]
#     ]

#     if data["father"]:
#         parent_data.append([
#             "Father",
#             data["father"]["name"],
#             data["father"]["aadhaar"],
#         ])

#     if data["mother"]:
#         parent_data.append([
#             "Mother",
#             data["mother"]["name"],
#             data["mother"]["aadhaar"],
#         ])

#     if len(parent_data) == 1:
#         parent_data.append(["-", "Not Available", "-"])

#     parent_table = Table(parent_data, colWidths=[100, 200, 150])
#     parent_table.setStyle(TableStyle([
#         ("GRID", (0,0), (-1,-1), 1, colors.black),
#         ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
#     ]))

#     elements.append(parent_table)

#     # -----------------------------------
#     # WIVES
#     # -----------------------------------
#     elements.append(Paragraph("Wives", section_style))

#     wives_data = [["Name", "Aadhaar"]]

#     for w in data["wives"]:
#         wives_data.append([w["name"], w["aadhaar"]])

#     if len(wives_data) == 1:
#         wives_data.append(["-", "-"])

#     wives_table = Table(wives_data, colWidths=[250, 200])
#     wives_table.setStyle(TableStyle([
#         ("GRID", (0,0), (-1,-1), 1, colors.black),
#         ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
#     ]))

#     elements.append(wives_table)

#     # -----------------------------------
#     # CHILDREN
#     # -----------------------------------
#     elements.append(Paragraph("Children", section_style))

#     children_data = [["Name", "Aadhaar", "Relation"]]

#     for c in data["children"]:
#         children_data.append([
#             c["name"],
#             c["aadhaar"],
#             c["relation_type"],
#         ])

#     if len(children_data) == 1:
#         children_data.append(["-", "-", "-"])

#     children_table = Table(children_data, colWidths=[200, 150, 100])
#     children_table.setStyle(TableStyle([
#         ("GRID", (0,0), (-1,-1), 1, colors.black),
#         ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
#     ]))

#     elements.append(children_table)

#     # -----------------------------------
#     # ALL MEMBERS
#     # -----------------------------------
#     elements.append(Paragraph("All Family Members", section_style))

#     members_data = [["Name", "Aadhaar", "Relation"]]

#     for m in data["members"]:
#         members_data.append([
#             m["name"],
#             m["aadhaar"],
#             m["relation_type"],
#         ])

#     members_table = Table(members_data, colWidths=[200, 150, 100])
#     members_table.setStyle(TableStyle([
#         ("GRID", (0,0), (-1,-1), 1, colors.black),
#         ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
#     ]))

#     elements.append(members_table)

#     # -----------------------------------
#     # BUILD PDF
#     # -----------------------------------
#     doc.build(elements)

#     buffer.seek(0)

#     return HttpResponse(
#         buffer,
#         content_type="application/pdf",
#         headers={
#             "Content-Disposition":
#             f'attachment; filename="Family_{aadhaar}.pdf"'
#         },
#     )
 

def family_pdf(request, aadhaar):

    family_response = get_family(request, aadhaar)
    if family_response.status_code != 200:
        return family_response

    data = json.loads(family_response.content)

    buffer = BytesIO()
    landscape_A4 = landscape(A4)
    page_width = landscape_A4[0] - 50  # ~792pt usable

    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape_A4,
        rightMargin=25,
        leftMargin=25,
        topMargin=25,
        bottomMargin=25,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "TitleStyle",
        parent=styles["Normal"],
        alignment=1,
        fontSize=15,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#1B1A1A"),
        spaceAfter=6,
        spaceBefore=0,
    )

    section_label_style = ParagraphStyle(
        "SectionLabel",
        parent=styles["Normal"],
        fontSize=10,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#514F4F"),
        spaceBefore=0,
        spaceAfter=3,
        leading=9,
    )

    cell_style = ParagraphStyle(
        "CellStyle",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        wordWrap='CJK',
        fontName="Helvetica",
    )

    elements = []

    # ─── TITLE ────────────────────────────────────────────────────────────────
    elements.append(Paragraph("Family Information Report", title_style))
    elements.append(HRFlowable(
        width=page_width,
        thickness=1.5,
        color=colors.HexColor("#888888"),
        spaceAfter=10,
    ))

    # ─── ALL FAMILY MEMBERS ───────────────────────────────────────────────────
    elements.append(Paragraph("ALL FAMILY MEMBERS", section_label_style))

    # ⭐ Head comes first, rest follow
    all_members = data.get("members", [])
    sorted_members = sorted(
        all_members,
        key=lambda m: 0 if m.get("relation_type") == "HEAD" else 1
    )

    # Fixed col widths — sum to page_width (792)
    # HeadName=110, Name=120, Aadhaar=95, Relation=60, Qual=82, Prof=82, ProfDetail=150, Schemes=93
    col_widths_members = [110, 120, 95, 60, 82, 82, 150, 93]

    head_name = data.get("family_head") or "-"

    members_data = [[
        "Head's Name", "Name", "Aadhaar", "Relation\nto Head",
        "Qualification", "Profession",
        "Professional Details", "Schemes Availed",
    ]]

    for m in sorted_members:
        # fetch full citizen record from DB
        try:
            citizen = Citizen.objects.get(aadhaar_card=m.get("aadhaar"))
        except Citizen.DoesNotExist:
            citizen = None

        members_data.append([
            Paragraph(head_name, cell_style),
            Paragraph(m.get("name") or "-", cell_style),
            Paragraph(str(m.get("aadhaar") or "-"), cell_style),
            Paragraph(m.get("relation_type") or "-", cell_style),
            Paragraph(citizen.qualification or "-" if citizen else "-", cell_style),
            Paragraph(citizen.profession or "-" if citizen else "-", cell_style),
            Paragraph(citizen.professional_details or "-" if citizen else "-", cell_style),
            Paragraph(citizen.schemes_applied or "-" if citizen else "-", cell_style),
        ])

    members_table = Table(members_data, colWidths=col_widths_members, repeatRows=1)
    members_table.setStyle(_base_table_style())
    elements.append(members_table)
    elements.append(Spacer(1, 16))

    # ─── SUMMARY ──────────────────────────────────────────────────────────────
    elements.append(Paragraph("SUMMARY", section_label_style))

    # Vertical two-column: label | value — only as wide as content needs
    summary_col_w = [120, 180]  # 300pt total, left-aligned
    summary_table = Table(
        [
            ["Family Head",    Paragraph(data.get("family_head", "-"), cell_style)],
            ["Total Members",  str(data.get("total_members", "-"))],
        ],
        colWidths=summary_col_w,
        hAlign='LEFT',
    )
    summary_table.setStyle(TableStyle([
        # Label column — gray bg
        ("BACKGROUND",  (0, 0), (0, -1),  colors.HexColor("#5a5a5a")),
        ("TEXTCOLOR",   (0, 0), (0, -1),  colors.white),
        ("FONTNAME",    (0, 0), (0, -1),  "Helvetica-Bold"),
        # Value column
        ("BACKGROUND",  (1, 0), (1, -1),  colors.white),
        ("ROWBACKGROUNDS", (1, 0), (1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
        ("FONTNAME",    (1, 0), (1, -1),  "Helvetica"),
        ("FONTSIZE",    (0, 0), (-1, -1), 8),
        ("ALIGN",       (0, 0), (-1, -1), "LEFT"),
        ("VALIGN",      (0, 0), (-1, -1), "MIDDLE"),
        ("GRID",        (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("PADDING",     (0, 0), (-1, -1), 6),
    ]))
    elements.append(summary_table)
    elements.append(Spacer(1, 16))

    # ─── PARENTS ──────────────────────────────────────────────────────────────
    # elements.append(Paragraph("PARENTS", section_label_style))

    # parent_data = [["Relation", "Name", "Aadhaar"]]
    # if data.get("father"):
    #     parent_data.append([
    #         "Father",
    #         Paragraph(data["father"]["name"] or "-", cell_style),
    #         data["father"]["aadhaar"] or "-",
    #     ])
    # if data.get("mother"):
    #     parent_data.append([
    #         "Mother",
    #         Paragraph(data["mother"]["name"] or "-", cell_style),
    #         data["mother"]["aadhaar"] or "-",
    #     ])
    # if len(parent_data) == 1:
    #     parent_data.append(["-", "Not Available", "-"])

    # Only as wide as needed: Relation=80, Name=200, Aadhaar=130 → 410pt
    # parents_table = Table(parent_data, colWidths=[80, 200, 130], hAlign='LEFT')
    # parents_table.setStyle(_base_table_style())
    # elements.append(parents_table)
    # elements.append(Spacer(1, 16))

    # # ─── WIVES ────────────────────────────────────────────────────────────────
    # elements.append(Paragraph("WIVES", section_label_style))

    # wives_data = [["Name", "Aadhaar"]]
    # for w in data.get("wives", []):
    #     wives_data.append([
    #         Paragraph(w["name"] or "-", cell_style),
    #         w["aadhaar"] or "-",
    #     ])
    # if len(wives_data) == 1:
    #     wives_data.append(["-", "-"])

    # # Name=200, Aadhaar=130 → 330pt
    # wives_table = Table(wives_data, colWidths=[200, 130], hAlign='LEFT')
    # wives_table.setStyle(_base_table_style())
    # elements.append(wives_table)

    # # ─── CHILDREN ─────────────────────────────────────────────────────────────
    # elements.append(Spacer(1, 16))
    # elements.append(Paragraph("CHILDREN", section_label_style))

    # children_data = [["Name", "Aadhaar", "Relation"]]
    # for c in data.get("children", []):
    #     children_data.append([
    #         Paragraph(c.get("name") or "-", cell_style),
    #         c.get("aadhaar") or "-",
    #         c.get("relation_type") or "-",
    #     ])
    # if len(children_data) == 1:
    #     children_data.append(["-", "-", "-"])

    # children_table = Table(children_data, colWidths=[200, 130, 80], hAlign='LEFT')
    # children_table.setStyle(_base_table_style())
    # elements.append(children_table)
    # ─── BUILD ────────────────────────────────────────────────────────────────
    doc.build(elements)
    buffer.seek(0)

    return HttpResponse(
        buffer,
        content_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Family_{aadhaar}.pdf"'},
    )


def _base_table_style():
    return TableStyle([
        ("BACKGROUND",     (0, 0), (-1, 0),  colors.HexColor("#5a5a5a")),
        ("TEXTCOLOR",      (0, 0), (-1, 0),  colors.white),
        ("FONTNAME",       (0, 1), (-1, -1), "Helvetica-Bold"),  # was Helvetica
        ("FONTSIZE",       (0, 1), (-1, -1), 9),                  # was 8
        ("ALIGN",          (0, 0), (-1, 0),  "LEFT"),
        ("VALIGN",         (0, 0), (-1, -1), "MIDDLE"),
        ("FONTNAME",       (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE",       (0, 1), (-1, -1), 8),
        ("ALIGN",          (0, 1), (-1, -1), "LEFT"),
        ("VALIGN",         (0, 1), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
        ("GRID",           (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("LINEBELOW",      (0, 0), (-1, 0),  1,   colors.HexColor("#444444")),
        ("TOPPADDING",     (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING",  (0, 0), (-1, -1), 6),
        ("LEFTPADDING",    (0, 0), (-1, -1), 7),
        ("RIGHTPADDING",   (0, 0), (-1, -1), 7),
    ])