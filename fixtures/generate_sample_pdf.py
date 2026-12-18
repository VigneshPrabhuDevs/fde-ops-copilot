from pathlib import Path


def build_minimal_multipage_pdf(output_path: Path) -> None:
    pages = [
        "Page 1: FDE Ops Copilot - Vendor SLA Summary (Vendor: Acme Cloud, SLA: 99.95%)",
        "Page 2: Quarantine Policy - Reject negative/zero amounts and unparseable dates.",
        "Page 3: Escalation Runbook - Route repeated batch_id anomalies to ops review.",
    ]

    objects: list[bytes] = []
    # 1: Catalog, 2: Pages
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    page_obj_ids = []
    content_entries: list[tuple[int, bytes]] = []
    next_id = 3
    font_id = next_id
    next_id += 1
    objects.append(
        f"{font_id} 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n".encode()
    )

    for text in pages:
        content_id = next_id
        page_id = next_id + 1
        next_id += 2
        page_obj_ids.append(f"{page_id} 0 R")
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 50 720 Td ({escaped}) Tj ET".encode("latin-1")
        content_obj = (
            f"{content_id} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode()
            + stream
            + b"\nendstream\nendobj\n"
        )
        page_obj = (
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n"
        ).encode()
        content_entries.append((content_id, content_obj))
        objects.append(content_obj)
        objects.append(page_obj)

    kids = " ".join(page_obj_ids)
    pages_obj = (
        f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_ids)} >>\nendobj\n"
    ).encode()
    objects.insert(1, pages_obj)

    # Rebuild ordered PDF with xref offsets
    ordered = sorted(
        [(int(obj.split(b" ", 1)[0]), obj) for obj in objects],
        key=lambda pair: pair[0],
    )
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0] * (len(ordered) + 1)
    for obj_id, obj_bytes in ordered:
        offsets[obj_id] = len(pdf)
        pdf.extend(obj_bytes)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(ordered) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, len(ordered) + 1):
        pdf.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode())

    pdf.extend(
        f"trailer\n<< /Size {len(ordered) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    output_path.write_bytes(bytes(pdf))


if __name__ == "__main__":
    target = Path(__file__).parent / "sample_ops_report.pdf"
    build_minimal_multipage_pdf(target)
    print(f"Wrote {target} ({target.stat().st_size} bytes)")
