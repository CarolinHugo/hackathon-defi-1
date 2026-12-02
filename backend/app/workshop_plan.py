"""Explicit preparation choices; these do not certify physical fabrication."""

import csv
import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal
from xml.sax.saxutils import escape

from pydantic import Field, StringConstraints

from .schemas import Input

REPORT_VERSION = 3
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]

WORKSHOP_FIELDS = {
    "fasteners": "Fixations : références, dimensions et quantités",
    "fastener_positions": "Positions des fixations et repères du gabarit",
    "drilling": "Perçages : diamètres, profondeurs et repères",
    "mold": "Moule et contrôle du rayon de cintrage",
    "adhesive": "Colle et référence de sa fiche technique",
    "clamping": "Serrage, cales et ordre de mise en pression",
    "cure_hours": "Durée de maintien selon la fiche de la colle (h)",
    "grain": "Sens du fil des plis et des flancs",
}


class WorkshopPlan(Input):
    fasteners: Note = ""
    fastener_positions: Note = ""
    drilling: Note = ""
    mold: Note = ""
    adhesive: Note = ""
    clamping: Note = ""
    cure_hours: float | None = Field(default=None, gt=0, le=10000)
    grain: Note = ""
    example: bool = False


class CornerOperation(Input):
    method: Literal["manual_finish"]
    instructions: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=12, max_length=2000)
    ]


class CornerPlan(Input):
    geometry_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    cutting_fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    tool_diameter_mm: float = Field(gt=0, le=100)
    operations: dict[
        Annotated[str, StringConstraints(pattern=r"^P[0-9]{2}$")], CornerOperation
    ] = Field(default_factory=dict, max_length=99)


def prepare_report(report, parameters, fingerprint):
    """Keep geometry findings intact and bind their chosen treatment to inputs."""
    workshop = parameters.workshop or WorkshopPlan()
    values = workshop.model_dump()
    missing = [
        {"key": key, "label": label}
        for key, label in WORKSHOP_FIELDS.items()
        if (values[key] is None if key == "cure_hours" else not values[key])
    ]
    plan = parameters.corner_plan
    cutting_fingerprint = hashlib.sha256(
        json.dumps(
            {
                "geometry": fingerprint,
                "stock_width": parameters.stock_width,
                "stock_height": parameters.stock_height,
                "tool_diameter": parameters.tool_diameter,
                "gap": parameters.gap,
                "plies": parameters.plies,
                "bending": parameters.bending,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    matches = bool(
        plan
        and plan.geometry_fingerprint == fingerprint
        and plan.cutting_fingerprint == cutting_fingerprint
        and plan.tool_diameter_mm == parameters.tool_diameter
    )
    unresolved, operations = [], []
    for issue in report["issues"]:
        if issue["severity"] != "warning":
            continue
        choice = plan.operations.get(issue["part_id"]) if matches else None
        if not choice or issue["code"] != "internal_radius":
            unresolved.append(issue["part_id"])
            continue
        operations.append(
            {
                "part_id": issue["part_id"],
                "method": choice.method,
                "instructions": choice.instructions,
                "deviation_mm": issue["deviation_mm"],
            }
        )
    report.update(
        version=REPORT_VERSION,
        geometry_fingerprint=fingerprint,
        cutting_fingerprint=cutting_fingerprint,
        approval_ready=report["ready"] and not missing and not unresolved,
        preparation={
            "missing_workshop_fields": missing,
            "unresolved_part_ids": unresolved,
            "corner_operations": operations,
            "corner_plan_matches": matches,
            "workshop": values,
            "status": "documented" if not missing and not unresolved else "incomplete",
        },
    )
    return report


def current_report(report):
    return bool(
        report
        and report.get("version") == REPORT_VERSION
        and report.get("cutting_fingerprint")
    )


def guide_sections(data, parameters, report):
    plan = report["preparation"]
    values = plan["workshop"]
    sections = [
        (
            "1. Identifier et contrôler les pièces",
            f"{len(report['parts'])} pièces repérées P01 à P{len(report['parts']):02d}. "
            "Comparer les vues cotées et les contours nominaux. Vérifier les épaisseurs, "
            "le fil, la fraise et les attaches. Préparer les parcours en FAO avant toute découpe.",
        ),
        (
            "2. Découper et reprendre les angles",
            f"Fraise choisie : {parameters.tool_diameter:g} mm ; espace : {parameters.gap:g} mm. "
            "Les contours CUT restent nominaux, sans compensation. Les reprises manuelles "
            "ci-dessous sont des opérations supplémentaires à exécuter sur gabarit ; "
            "elles ne sont pas incluses dans un parcours machine.",
        ),
    ]
    for issue in report["issues"]:
        if issue["severity"] == "blocker":
            sections.append(("Point bloquant", issue["message"]))
    operations = {v["part_id"]: v for v in plan["corner_operations"]}
    for issue in report["issues"]:
        if issue["severity"] != "warning":
            continue
        operation = operations.get(issue["part_id"])
        text = issue["message"] + " "
        text += (
            "Reprise manuelle prévue : " + operation["instructions"]
            if operation
            else "Traitement à renseigner avant validation du dossier."
        )
        sections.append((issue["part_id"] + " - Angles intérieurs", text))
    for title, keys in [
        ("3. Préparer le moule et le fil du bois", ["mold", "grain"]),
        ("4. Lameller-coller la coque", ["adhesive", "clamping", "cure_hours"]),
        (
            "5. Positionner et percer sur gabarit",
            ["fasteners", "fastener_positions", "drilling"],
        ),
    ]:
        text = []
        for key in keys:
            value = values[key]
            if key == "cure_hours" and value is not None:
                value = f"{value:g} h"
            text.append(
                f"{WORKSHOP_FIELDS[key]} : {value if value not in ('', None) else 'À renseigner'}. "
            )
        sections.append((title, "\n".join(text)))
    sections.extend(
        [
            ("Principe d’assemblage choisi", parameters.assembly_notes),
            (
                "6. Monter à blanc et contrôler avant usage",
                "Contrôler les appuis, les jeux, l’équerrage, le retour élastique, "
                "les fixations et la stabilité. Effectuer un essai du procédé et "
                "faire vérifier la résistance par l’atelier avant usage. "
                "Ce document est une préparation, pas une validation atelier.",
            ),
        ]
    )
    return sections


def write_workshop_files(data, parameters, report, directory):
    from reportlab import rl_config
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )

    for name, file in [("Workshop", "Vera.ttf"), ("WorkshopBold", "VeraBd.ttf")]:
        if name not in pdfmetrics.getRegisteredFontNames():
            font = next(
                Path(p) / file
                for p in rl_config.TTFSearchPath
                if (Path(p) / file).exists()
            )
            pdfmetrics.registerFont(TTFont(name, str(font)))
    status = (
        "Préparation documentée - à vérifier en atelier"
        if report["approval_ready"]
        else "Préparation incomplète - dossier non validable"
    )
    example = report["preparation"]["workshop"]["example"]
    sections = guide_sections(data, parameters, report)
    fingerprint = data["fingerprint"]
    heading = "Notice de préparation et de montage"
    html = [
        '<!doctype html><html lang="fr"><meta charset="utf-8"><title>Guide d’assemblage</title>',
        "<style>body{font:16px system-ui;max-width:850px;margin:40px auto;line-height:1.6;padding:20px}p{white-space:pre-wrap;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:8px;text-align:left}img{max-width:100%}</style>",
        f"<h1>{heading}</h1><p>{status}</p>",
        f"<p>Géométrie : {fingerprint}. Source : {escape(data['source_asset_id'])}.</p>",
        "<p>Choix chargés depuis un exemple : à adapter au matériau et aux fiches techniques de l’atelier.</p>"
        if example
        else "",
        '<p><a href="technical-plan.pdf">Plan coté</a> · <a href="assembly-guide.pdf">Notice PDF</a> · <a href="machining-operations.csv">Opérations CSV</a></p>',
        '<img src="technical-plan.svg" alt="Vues cotées du modèle de référence">',
        "<h2>Nomenclature</h2><table><tr><th>Repère</th><th>Pièce</th><th>Épaisseur</th></tr>",
    ]
    for part in report["parts"]:
        html.append(
            f"<tr><td>{part['part_id']}</td><td>{escape(part['name'])}</td><td>{part['thickness_mm']:g} mm</td></tr>"
        )
    html.append("</table>")
    html.extend(
        f"<h2>{escape(title)}</h2><p>{escape(text)}</p>" for title, text in sections
    )
    html.append(
        "<p>Profil Y/Z et paramètres dans parameters.json. Références Atto © Anthony.</p></html>"
    )
    (directory / "assembly-guide.html").write_text("\n".join(html), encoding="utf-8")
    styles = getSampleStyleSheet()
    for style in [styles[name] for name in ("BodyText", "Heading2", "Title")]:
        style.fontName = (
            "WorkshopBold"
            if style.name.startswith(("Heading", "Title"))
            else "Workshop"
        )
        style.fontSize = 10 if style.name == "BodyText" else style.fontSize
        style.leading = max(style.leading, style.fontSize * 1.4)
    story = []

    def paragraph(text, style="BodyText"):
        return Paragraph(escape(text).replace("\n", "<br/>"), styles[style])

    story.extend([paragraph(heading, "Title"), paragraph(status), Spacer(1, 4 * mm)])
    if example:
        story.append(
            paragraph(
                "Choix d’exemple : à adapter au matériau et aux fiches techniques de l’atelier."
            )
        )
    story.extend([paragraph("Nomenclature", "Heading2")])
    rows = [["Repère", "Pièce", "Épaisseur"]] + [
        [part["part_id"], part["name"], f"{part['thickness_mm']:g} mm"]
        for part in report["parts"]
    ]
    table = Table(
        rows, colWidths=[22 * mm, 102 * mm, 35 * mm], repeatRows=1, hAlign="LEFT"
    )
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "Workshop"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#efe4d2")),
                ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#bbb")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(table)
    for title, text in sections:
        story.extend([paragraph(title, "Heading2"), paragraph(text)])

    def footer(canvas, doc):
        canvas.setFont("Workshop", 8)
        canvas.drawString(
            18 * mm, 12 * mm, f"Géométrie {fingerprint[:16]} - page {doc.page}"
        )
        canvas.drawRightString(192 * mm, 12 * mm, "Références Atto © Anthony")

    doc = SimpleDocTemplate(
        str(directory / "assembly-guide.pdf"),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title=heading,
        author="Hugo Carolin",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    with (directory / "machining-operations.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        fields = ["part_id", "method", "deviation_mm", "instructions"]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for operation in report["preparation"]["corner_operations"]:
            values = {key: operation[key] for key in fields}
            if values["instructions"].startswith(
                ("=", "+", "-", "@", "\t", "\r", "\n")
            ):
                values["instructions"] = "'" + values["instructions"]
            writer.writerow(values)
